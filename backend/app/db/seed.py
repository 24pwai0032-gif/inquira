"""Recorded demo runs: export them to a JSON file, and load them into an empty database.

Free hosting plans start every deploy with an empty disk, so the runs that replay mode and the
library show would be gone. `scripts/export_demo_runs.py` writes chosen runs (run, events,
sources, claims, report) to `demo/demo-runs.json`; with SEED_DEMO_RUNS=true the API loads any of
them that are missing at startup. No API key or cache entry is in the file, and email addresses
found in scraped text (paper excerpts often carry an author's) are removed, since the file is
committed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from sqlmodel import select

from app.db.models import AgentEvent, ClaimRow, ReportRow, Run, SourceRow
from app.db.session import SessionFactory

FORMAT = 1
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
EMAIL_REMOVED = "[email removed]"


def scrub_emails(value: Any) -> Any:
    """Replace email addresses in every string of a JSON-like value."""
    if isinstance(value, str):
        return EMAIL.sub(EMAIL_REMOVED, value)
    if isinstance(value, list):
        return [scrub_emails(v) for v in value]
    if isinstance(value, dict):
        return {k: scrub_emails(v) for k, v in value.items()}
    return value


async def export_runs(sessions: SessionFactory, run_ids: list[str]) -> dict[str, Any]:
    runs: list[dict[str, Any]] = []
    async with sessions() as db:
        for run_id in run_ids:
            run = await db.get(Run, run_id)
            if run is None or run.status != "done":
                raise ValueError(f"{run_id}: not a finished run")
            rows = {
                "run": run,
                "events": (
                    await db.exec(
                        select(AgentEvent)
                        .where(AgentEvent.run_id == run_id)
                        .order_by(AgentEvent.seq)
                    )
                ).all(),
                "sources": (
                    await db.exec(select(SourceRow).where(SourceRow.run_id == run_id))
                ).all(),
                "claims": (await db.exec(select(ClaimRow).where(ClaimRow.run_id == run_id))).all(),
                "report": (
                    await db.exec(select(ReportRow).where(ReportRow.run_id == run_id))
                ).one(),
            }
            runs.append(
                {
                    "run": rows["run"].model_dump(mode="json"),
                    "events": [e.model_dump(mode="json", exclude={"id"}) for e in rows["events"]],
                    "sources": [s.model_dump(mode="json") for s in rows["sources"]],
                    "claims": [c.model_dump(mode="json", exclude={"id"}) for c in rows["claims"]],
                    "report": rows["report"].model_dump(mode="json"),
                }
            )
    return {"format": FORMAT, "runs": scrub_emails(runs)}


async def import_runs(sessions: SessionFactory, data: dict[str, Any]) -> int:
    """Insert each run that is not in the database yet. Returns how many were added."""
    if data.get("format") != FORMAT:
        raise ValueError(f"unknown demo file format {data.get('format')!r}")
    added = 0
    async with sessions() as db:
        for item in data["runs"]:
            if await db.get(Run, item["run"]["id"]) is not None:
                continue
            db.add(Run.model_validate(item["run"]))
            await db.flush()
            db.add_all(SourceRow.model_validate(s) for s in item["sources"])
            db.add_all(ClaimRow.model_validate(c) for c in item["claims"])
            db.add(ReportRow.model_validate(item["report"]))
            db.add_all(AgentEvent.model_validate(e) for e in item["events"])
            added += 1
        await db.commit()
    return added


def read_demo_file(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


async def seed_from_file(sessions: SessionFactory, path: Path) -> int:
    data = read_demo_file(path)  # a small file read once at startup
    return await import_runs(sessions, data) if data else 0
