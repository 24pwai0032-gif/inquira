"""Run the research pipeline in the terminal.

    uv run python -m app.cli "your question" [--depth quick] [--audience "..."] [--style apa]
                                             [--yes] [--no-cache]

The run pauses twice, like the web app: the Clarifier may ask up to 3 questions, and you approve
or edit the plan. --yes skips both pauses (the Clarifier then picks sensible defaults).
Prints agent events live, then the plan, the sources and the report. Saves the report and the
run metrics (LLM calls, tokens, time, Groq requests per model, Tavily credits) to backend/exports/.
Checkpoints go to CHECKPOINT_DB, so a paused run survives a crash of this process.
"""

import argparse
import asyncio
import json
import sys
import time
import uuid
from typing import Any

from langgraph.types import Command

from app.agents.citation import check_markers
from app.core.config import BACKEND_DIR, get_settings
from app.graph.builder import build_graph, sqlite_checkpointer
from app.services.container import create_services
from app.services.export import to_markdown
from app.services.usage import TAVILY, DayUsage

EXPORTS = BACKEND_DIR / "exports"
QUIET_EVENTS = {"source_found", "source_ranked", "section_written", "plan_ready", "clarify_needed"}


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
    elif kind == "loop":
        text = f"LOOP {e.get('kind')} (round {e.get('round')}): {e.get('reason')}"
    elif kind == "review_scored":
        verdict = "passed" if e.get("passed") else "below the pass mark"
        text = f"Review score {e.get('overall'):.2f}, {verdict}"
    else:
        text = f"{kind}: {e}"
    return f"[{ts}] {text}"


def read_line(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:  # not a terminal: skip the question
        return ""


def ask_questions(questions: list[str]) -> list[str]:
    print("\n=== The Clarifier has a few questions (press Enter to skip one)", flush=True)
    return [read_line(f"  {q} > ") for q in questions]


def edit_plan(plan: dict[str, Any], line: str) -> str | None:
    """Apply one edit line to the plan in place. Returns an error message or None."""
    subs = plan["sub_questions"]
    words = line.split(maxsplit=1)
    if words and words[0].lower() == "drop" and len(words) == 2:
        ids = [q["id"] for q in subs]
        if words[1] not in ids:
            return f"No sub-question {words[1]}"
        if len(subs) <= 3:
            return "A plan needs at least 3 sub-questions"
        plan["sub_questions"] = [q for q in subs if q["id"] != words[1]]
        return None
    qid, sep, text = line.partition(":")
    match = next((q for q in subs if q["id"] == qid.strip()), None)
    if not sep or match is None or not text.strip():
        return "Use 'Q2: new wording' or 'drop Q3'"
    match["text"] = text.strip()
    match["search_queries"] = [text.strip(), f"{text.strip()} research"]
    return None


def review_plan(plan: dict[str, Any]) -> Any:
    print("\n=== Plan for your approval\n" + plan["brief"])
    for q in plan["sub_questions"]:
        papers = ", papers too" if q["needs_papers"] else ""
        print(f"  {q['id']}. {q['text']}  ({len(q['search_queries'])} searches{papers})")
    print("  Report sections: " + "; ".join(s["title"] for s in plan["outline"]))
    print("Press Enter or y to approve. To change it: 'Q2: new wording' or 'drop Q3'.")
    edited = False
    while (line := read_line("plan > ")).lower() not in ("", "y", "yes"):
        if error := edit_plan(plan, line):
            print(f"  {error}")
        else:
            edited = True
            print("  Done. More edits, or Enter to approve.")
    return {"plan": plan} if edited else {"approved": True}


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
        payload: Any = {
            "run_id": run_id,
            "question": args.question,
            "depth": args.depth,
            "audience": args.audience,
            "citation_style": args.style,
            "auto_approve": args.yes,
        }
        config = {
            "configurable": {"thread_id": run_id, "deps": services.deps},
            "max_concurrency": settings.max_parallel_agents,
            "recursion_limit": 80,
        }
        print(f"Run {run_id} · depth {args.depth} · {args.question}\n", flush=True)
        paused = 0.0
        started = time.perf_counter()
        async with sqlite_checkpointer(settings.resolve_path(settings.checkpoint_db)) as saver:
            graph = build_graph(checkpointer=saver)
            while True:
                async for chunk in graph.astream(payload, config, stream_mode="custom"):
                    if line := format_event(chunk):
                        print(line, flush=True)
                snapshot = await graph.aget_state(config)
                if not snapshot.interrupts:
                    final: dict[str, Any] = snapshot.values
                    break
                pause = snapshot.interrupts[0].value
                waiting = time.perf_counter()
                if pause["type"] == "clarify":
                    payload = Command(resume=ask_questions(pause["questions"]))
                else:
                    payload = Command(resume=review_plan(pause["plan"]))
                paused += time.perf_counter() - waiting
        duration = time.perf_counter() - started - paused
        spent = usage_delta(before, await usage.all_today())

        plan = final["plan"]
        print("\n=== Plan\n" + plan.brief)
        for sq in plan.sub_questions:
            print(f"  {sq.id}. {sq.text}  (queries: {len(sq.search_queries)})")
        print("\n=== Sources")
        for s in final["ranked_sources"]:
            mark = " " if s.keep else "x"
            print(f" {mark}[{s.id}] {s.title} ({s.publisher}, credibility {s.credibility:.1f})")

        report = final["report"]
        markdown = to_markdown(report)
        kept = {s.id for s in final["ranked_sources"] if s.keep}
        check = check_markers([report.summary, *(s.markdown for s in report.sections)], kept)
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
            "sources_kept": len(kept),
            "papers": sum(s.kind == "paper" for s in final["ranked_sources"]),
            "findings": len(final.get("ranked_findings", [])),
            "claims": {
                status: sum(c.status == status for c in final.get("verified_claims", []))
                for status in ("supported", "weak", "unsupported")
            },
            "research_rounds": final.get("research_round", 0),
            "revisions": final.get("revision", 0),
            "review_overall": final["review"].overall,
            "review_passed": final["review"].passed,
            "references": len(report.references),
            "removed_claims": len(report.removed_claims),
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
            f"  Research rounds {metrics['research_rounds']}, revisions {metrics['revisions']}, "
            f"review {metrics['review_overall']:.2f} "
            f"({'passed' if metrics['review_passed'] else 'not passed'}), "
            f"claims {metrics['claims']}"
        )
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
    parser.add_argument("--yes", action="store_true", help="skip both pauses (no questions)")
    parser.add_argument("--no-cache", action="store_true", help="skip the LLM and search caches")
    raise SystemExit(asyncio.run(run_cli(parser.parse_args())))


if __name__ == "__main__":
    main()
