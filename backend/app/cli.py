"""Run the research pipeline in the terminal.

    uv run python -m app.cli "your question" [--depth quick] [--audience "..."] [--no-cache]

Prints agent events live, then the plan, the sources and the report. Saves the report and the
run metrics (LLM calls, tokens, time, Groq requests per model, Tavily credits) to backend/exports/.
"""

import argparse
import asyncio
import json
import sys
import time
import uuid
from typing import Any

from app.agents.citation import check_markers
from app.core.config import BACKEND_DIR, get_settings
from app.graph.builder import build_graph
from app.schemas.agents import ClarifiedGoal
from app.services.container import create_services
from app.services.usage import TAVILY, DayUsage

EXPORTS = BACKEND_DIR / "exports"
QUIET_EVENTS = {"source_found", "source_ranked", "section_written"}


def format_event(e: dict[str, Any]) -> str | None:
    kind = e.get("type")
    if kind in QUIET_EVENTS:
        return None
    who = " ".join(str(p) for p in (e.get("agent"), e.get("instance")) if p)
    ts = str(e.get("ts", ""))[11:19]
    if kind == "agent_started":
        text = f"{who} started"
    elif kind == "agent_finished":
        cached = ", cached" if e.get("cached") else ""
        text = (
            f"{who} done: {e.get('llm_calls', 0)} calls, {e.get('tokens', 0)} tokens, "
            f"{e.get('latency_ms', 0) / 1000:.1f}s{cached}"
        )
    elif kind == "agent_log":
        text = f"{who} · {e.get('message')}"
    elif kind == "warning":
        text = f"WARNING {who}: {e.get('message')}".replace("  ", " ")
    elif kind == "rate_limited":
        text = f"Waiting {e.get('wait_s')}s for the Groq rate limit ({e.get('model')})"
    else:
        text = f"{kind}: {e}"
    return f"[{ts}] {text}"


def report_markdown(state: dict[str, Any]) -> str:
    draft = state["draft"]
    lines = [f"# {draft.title}", "", "## Summary", "", draft.summary, ""]
    for section in draft.sections:
        lines += [f"## {section.title}", "", section.markdown, ""]
    lines += ["## Sources", ""]
    lines += [f"- [{s.id}] {s.title}. {s.publisher}. {s.url}" for s in state["ranked_sources"]]
    return "\n".join(lines) + "\n"


def usage_delta(before: dict[str, DayUsage], after: dict[str, DayUsage]) -> dict[str, int]:
    return {
        model: now.requests - before.get(model, DayUsage()).requests
        for model, now in after.items()
        if now.requests - before.get(model, DayUsage()).requests
    }


async def run_cli(args: argparse.Namespace) -> int:
    settings = get_settings()
    if not settings.has_groq_key:
        print("GROQ_API_KEY is empty in backend/.env.")
        return 1
    services = await create_services(settings, cache_enabled=False if args.no_cache else None)
    try:
        usage = services.deps.usage
        before = await usage.all_today()
        run_id = "r_" + uuid.uuid4().hex[:12]
        initial = {
            "run_id": run_id,
            "question": args.question,
            "depth": args.depth,
            "audience": args.audience,
            "citation_style": args.style,
            # Phase 1: no Clarifier yet, so the goal is the question as asked.
            "clarified_goal": ClarifiedGoal(
                goal=args.question, audience=args.audience, scope_in=[], scope_out=[]
            ),
            "research_round": 0,
            "revision": 0,
        }
        config = {
            "configurable": {"thread_id": run_id, "deps": services.deps},
            "max_concurrency": settings.max_parallel_agents,
            "recursion_limit": 50,
        }
        print(f"Run {run_id} · depth {args.depth} · {args.question}\n", flush=True)
        started = time.perf_counter()
        final: dict[str, Any] = {}
        async for mode, chunk in build_graph().astream(
            initial, config, stream_mode=["custom", "values"]
        ):
            if mode == "custom":
                if line := format_event(chunk):
                    print(line, flush=True)
            else:
                final = chunk
        duration = time.perf_counter() - started
        spent = usage_delta(before, await usage.all_today())

        plan = final["plan"]
        print("\n=== Plan\n" + plan.brief)
        for sq in plan.sub_questions:
            print(f"  {sq.id}. {sq.text}  (queries: {len(sq.search_queries)})")
        print("\n=== Sources")
        for s in final["ranked_sources"]:
            print(f"  [{s.id}] {s.title} ({s.publisher})")

        markdown = report_markdown(final)
        draft = final["draft"]
        check = check_markers(
            [draft.summary, *(s.markdown for s in draft.sections)],
            {s.id for s in final["ranked_sources"]},
        )
        print("\n=== Report\n")
        print(markdown)

        groq = {m: n for m, n in spent.items() if m != TAVILY}
        metrics = {
            "run_id": run_id,
            "question": args.question,
            "depth": args.depth,
            "duration_s": round(duration, 1),
            "llm_calls": final.get("llm_calls", 0),
            "tokens": final.get("tokens_used", 0),
            "groq_requests": sum(groq.values()),
            "groq_requests_by_model": groq,
            "tavily_credits": spent.get(TAVILY, 0),
            "sources": len(final["ranked_sources"]),
            "findings": len(final.get("ranked_findings", [])),
            "citation_markers": check.total,
            "unknown_markers": check.unknown,
            "warnings": final.get("warnings", []),
        }
        EXPORTS.mkdir(exist_ok=True)
        (EXPORTS / f"{run_id}.md").write_text(markdown, encoding="utf-8")
        (EXPORTS / f"{run_id}.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

        print("=== Metrics")
        print(
            f"  {metrics['duration_s']}s · {metrics['llm_calls']} LLM calls · "
            f"{metrics['tokens']} tokens · {metrics['tavily_credits']} Tavily credits"
        )
        print(f"  Groq requests by model: {groq or 'none (all cached)'}")
        print(
            f"  Citations: {check.total} markers, "
            + ("all point to stored sources" if check.ok else f"UNKNOWN ids: {check.unknown}")
        )
        if metrics["warnings"]:
            print("  Warnings:\n    " + "\n    ".join(metrics["warnings"]))
        print(f"  Saved exports/{run_id}.md and exports/{run_id}.json")
        return 0 if check.ok else 2
    finally:
        await services.close()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Run the Inquira pipeline in the terminal.")
    parser.add_argument("question")
    parser.add_argument("--depth", choices=["quick", "standard", "deep"], default="quick")
    parser.add_argument("--audience", default="general readers")
    parser.add_argument("--style", choices=["apa", "ieee"], default="apa")
    parser.add_argument("--no-cache", action="store_true", help="skip the LLM and search caches")
    raise SystemExit(asyncio.run(run_cli(parser.parse_args())))


if __name__ == "__main__":
    main()
