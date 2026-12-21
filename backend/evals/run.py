"""Run the eval set and write evals/results/<date>.json (docs/12-evals.md).

Talks to a running API, so every run is stored and can be replayed:

    uv run python -m evals.run --limit 10              # reuse finished runs, start the rest
    uv run python -m evals.run --judge-only            # judge stored runs only, start none
    uv run python -m evals.run --ids e01,e05 --fresh   # start new runs even if some exist

A run that already finished for the same question and depth is reused unless --fresh, so the
set can be spread over several days of free quota. Each new run costs about 20 to 25 Groq
requests; each judgement costs one large-model request (cached for an unchanged report).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings
from app.services.container import create_services
from app.services.llm import LLMService
from evals.judge import CRITERIA, PASS_MARK, EvalItem, code_checks, judge

EVALS_DIR = Path(__file__).resolve().parent
QUERIES = EVALS_DIR / "queries.jsonl"
RESULTS_DIR = EVALS_DIR / "results"
FINISHED = {"done", "failed", "cancelled"}


class QuotaExhausted(Exception):
    """No run of this depth fits in today's free requests."""


def load_items(path: Path = QUERIES) -> list[EvalItem]:
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            items.append(EvalItem(**json.loads(line)))
    return items


def select(items: list[EvalItem], ids: str | None, limit: int, depth: str | None) -> list[EvalItem]:
    chosen = [i for i in items if not ids or i.id in {x.strip() for x in ids.split(",")}]
    if depth:
        chosen = [EvalItem(i.id, i.question, depth, i.type, i.must_cover) for i in chosen]
    return chosen[:limit]


async def finished_runs(api: httpx.AsyncClient) -> dict[tuple[str, str], str]:
    """(question, depth) -> run id of the newest finished report."""
    res = await api.get("/reports", params={"limit": 200})
    res.raise_for_status()
    latest: dict[tuple[str, str], tuple[str, str]] = {}
    for r in res.json():
        key = (r["question"].strip().lower(), r["depth"])
        if key not in latest or r["created_at"] > latest[key][0]:
            latest[key] = (r["created_at"], r["run_id"])
    return {k: v[1] for k, v in latest.items()}


MAX_POLL_ERRORS = 5


async def start_run(
    api: httpx.AsyncClient, item: EvalItem, *, poll_s: float = 4.0, timeout_s: float = 1800
) -> str:
    usage = (await api.get("/usage")).json()
    if usage["runs_left"].get(item.depth, 0) < 1:
        raise QuotaExhausted(f"no {item.depth} run left today")
    res = await api.post(
        "/runs", json={"question": item.question, "depth": item.depth, "auto_approve": True}
    )
    if res.status_code == 429:
        raise QuotaExhausted(res.json().get("detail", "quota"))
    res.raise_for_status()
    run_id = res.json()["run_id"]
    print(f"  {item.id}: started {run_id}", flush=True)
    waited, errors = 0.0, 0
    while waited < timeout_s:
        await asyncio.sleep(poll_s)
        waited += poll_s
        try:
            run = (await api.get(f"/runs/{run_id}")).json()
        except httpx.TransportError as exc:
            # The run keeps going on the server; one slow answer is no reason to give up on it.
            errors += 1
            if errors >= MAX_POLL_ERRORS:
                raise
            print(f"  {item.id}: status check failed ({describe(exc)}), retrying", flush=True)
            continue
        errors = 0
        if run["status"] in FINISHED:
            if run["status"] != "done":
                raise RuntimeError(f"{run_id} ended {run['status']}: {run.get('error')}")
            return run_id
    raise TimeoutError(f"{run_id} did not finish in {timeout_s:.0f} s")


def describe(exc: Exception) -> str:
    """Some httpx errors (timeouts) have an empty message; the class name still says what broke."""
    return f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__


async def evaluate(
    item: EvalItem, run_id: str, api: httpx.AsyncClient, llm: LLMService
) -> dict[str, Any]:
    run = (await api.get(f"/runs/{run_id}")).json()
    report = (await api.get(f"/reports/{run['report_id']}")).json()
    checks = code_checks(item, run, report)
    verdict = await judge(llm, item, run, report)
    return {
        "id": item.id,
        "type": item.type,
        "depth": item.depth,
        "question": item.question,
        "run_id": run_id,
        "report_id": run["report_id"],
        "review_score": (report.get("review") or {}).get("overall"),
        **verdict.to_dict(),
        "checks": checks.__dict__,
    }


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    if not results:
        return {"n": 0}
    n = len(results)
    avg = lambda xs: round(sum(xs) / len(xs), 3)  # noqa: E731
    return {
        "n": n,
        "average": avg([r["mean"] for r in results]),
        "passed": sum(1 for r in results if r["passed"]),
        "criteria": {c: avg([r["scores"][c] for r in results]) for c in CRITERIA},
        "markers_valid_pct": avg([r["checks"]["markers_valid_pct"] for r in results]),
        "llm_calls": avg([r["checks"]["llm_calls"] for r in results]),
        "seconds": avg([r["checks"]["seconds"] for r in results]),
        "gate_met": avg([r["mean"] for r in results]) >= PASS_MARK,
    }


def table(results: list[dict[str, Any]]) -> str:
    head = "id   type        depth    fact cite comp srcq eff  mean  pass markers calls  secs"
    rows = [head, "-" * len(head)]
    for r in sorted(results, key=lambda x: x["id"]):
        s, c = r["scores"], r["checks"]
        rows.append(
            f"{r['id']:<4} {r['type']:<11} {r['depth']:<8} "
            + " ".join(f"{s[k]:.2f}" for k in CRITERIA)
            + f" {r['mean']:.3f} {'yes ' if r['passed'] else 'no  '} "
            f"{c['markers_valid_pct']:>6.1f}% {c['llm_calls']:>5} {c['seconds']:>5.0f}"
        )
    return "\n".join(rows)


def merge(path: Path, new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Results of earlier days stay; an item judged again replaces its old entry."""
    old = json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else []
    keep = {(r["id"], r["depth"]): r for r in old}
    keep.update({(r["id"], r["depth"]): r for r in new})
    return list(keep.values())


async def main(argv: list[str] | None = None, *, llm: LLMService | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.run", description=__doc__)
    parser.add_argument("--api", default="http://localhost:8000/api")
    parser.add_argument("--depth", choices=["quick", "standard", "deep"], default=None)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--ids", default=None, help="comma separated, for example e01,e05")
    parser.add_argument("--judge-only", action="store_true", help="start no runs")
    parser.add_argument("--fresh", action="store_true", help="start runs even if some exist")
    parser.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)

    items = select(load_items(), args.ids, args.limit, args.depth)
    services = None
    if llm is None:
        services = await create_services(Settings())
        llm = services.deps.llm
    results: list[dict[str, Any]] = []
    skipped: list[str] = []
    try:
        async with httpx.AsyncClient(base_url=args.api, timeout=60) as api:
            existing = await finished_runs(api)
            for item in items:
                run_id = None if args.fresh else existing.get((item.question.lower(), item.depth))
                if run_id is None and args.judge_only:
                    skipped.append(item.id)
                    continue
                try:
                    run_id = run_id or await start_run(api, item)
                    results.append(await evaluate(item, run_id, api, llm))
                    r = results[-1]
                    print(f"  {item.id}: {r['mean']:.3f} ({run_id})", flush=True)
                except QuotaExhausted as exc:
                    print(f"  stopping: {exc}. Run again tomorrow to continue.", flush=True)
                    skipped.extend(i.id for i in items[items.index(item) :])
                    break
                except (RuntimeError, TimeoutError, httpx.HTTPError) as exc:
                    print(f"  {item.id}: {describe(exc)}", flush=True)
                    skipped.append(item.id)
    finally:
        if services is not None:
            await services.close()

    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{datetime.now(UTC).date().isoformat()}.json"
    merged = merge(path, results)
    body = {"date": path.stem, "summary": summarise(merged), "items": merged}
    path.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print()
    print(table(merged))
    print()
    s = body["summary"]
    if s["n"]:
        print(
            f"{s['n']} judged, average {s['average']:.3f} (gate {PASS_MARK}), "
            f"{s['passed']} passed, markers valid {s['markers_valid_pct']:.1f}%, "
            f"{s['llm_calls']:.0f} LLM calls and {s['seconds']:.0f} s per run"
        )
    if skipped:
        print(f"not judged this time: {', '.join(skipped)}")
    print(f"written to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
