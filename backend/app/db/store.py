"""Database reads and writes for runs, events and reports (one place for the runner and the API)."""

from datetime import datetime
from typing import Any

from sqlalchemy import func
from sqlmodel import col, select

from app.db.models import AgentEvent, ClaimRow, ReportRow, Run, SourceRow, utcnow
from app.db.session import SessionFactory
from app.schemas.agents import CitedReport, DraftSection, RankedSource, Reference, VerifiedClaim
from app.services.export import to_markdown

TERMINAL = {"done", "failed", "cancelled"}
PAUSED = {"awaiting_answers", "awaiting_plan"}


def report_id_for(run_id: str) -> str:
    return "rep_" + run_id.removeprefix("r_")


class RunStore:
    def __init__(self, sessions: SessionFactory) -> None:
        self.sessions = sessions

    # ------------------------------------------------------------------ runs

    async def create_run(self, run: Run) -> Run:
        async with self.sessions() as s:
            s.add(run)
            await s.commit()
        return run

    async def get_run(self, run_id: str) -> Run | None:
        async with self.sessions() as s:
            return await s.get(Run, run_id)

    async def update_run(self, run_id: str, **fields: Any) -> Run | None:
        async with self.sessions() as s:
            run = await s.get(Run, run_id)
            if run is None:
                return None
            for key, value in fields.items():
                setattr(run, key, value)
            s.add(run)
            await s.commit()
            await s.refresh(run)
            return run

    async def fail_orphans(self) -> int:
        """Runs left 'running' by a stopped server cannot continue in memory: mark them failed."""
        async with self.sessions() as s:
            rows = (
                await s.exec(
                    select(Run).where(col(Run.status).in_(["running", "writing", "reviewing"]))
                )
            ).all()
            for run in rows:
                run.status = "failed"
                run.error = "The server restarted during this run. Start it again."
                run.finished_at = utcnow()
                s.add(run)
            await s.commit()
            return len(rows)

    async def latest_done_run(self, depth: str | None = None) -> Run | None:
        async with self.sessions() as s:
            query = select(Run).where(Run.status == "done", col(Run.replay_of).is_(None))
            rows = (await s.exec(query.order_by(col(Run.created_at).desc()))).all()
        for run in rows:
            if depth is None or run.depth == depth:
                return run
        return rows[0] if rows else None

    # ------------------------------------------------------------------ events

    async def add_event(self, run_id: str, seq: int, event: dict[str, Any]) -> None:
        async with self.sessions() as s:
            s.add(
                AgentEvent(
                    run_id=run_id,
                    seq=seq,
                    type=event["type"],
                    agent=event.get("agent"),
                    data=event,
                )
            )
            await s.commit()

    async def last_seq(self, run_id: str) -> int:
        async with self.sessions() as s:
            value = (
                await s.exec(select(func.max(AgentEvent.seq)).where(AgentEvent.run_id == run_id))
            ).one()
        return int(value or 0)

    async def events_after(self, run_id: str, seq: int = 0) -> list[AgentEvent]:
        async with self.sessions() as s:
            query = (
                select(AgentEvent)
                .where(AgentEvent.run_id == run_id, AgentEvent.seq > seq)
                .order_by(col(AgentEvent.seq))
            )
            return list((await s.exec(query)).all())

    # ------------------------------------------------------------------ results

    async def save_result(self, run_id: str, state: dict[str, Any]) -> str:
        """Store the ranked sources, checked claims and the cited report of a finished run."""
        report: CitedReport = state["report"]
        review = state.get("review")
        rid = report_id_for(run_id)
        sources: list[RankedSource] = state.get("ranked_sources", [])
        claims: list[VerifiedClaim] = state.get("verified_claims", [])
        async with self.sessions() as s:
            for src in sources:
                await s.merge(
                    SourceRow(
                        run_id=run_id,
                        **src.model_dump(include=set(SourceRow.model_fields) - {"run_id"}),
                    )
                )
            for c in claims:
                s.add(
                    ClaimRow(
                        run_id=run_id,
                        text=c.claim,
                        source_ids=c.source_ids,
                        status=c.status,
                        note=c.note,
                    )
                )
            await s.merge(
                ReportRow(
                    id=rid,
                    run_id=run_id,
                    title=report.title,
                    summary=report.summary,
                    markdown=to_markdown(report),
                    sections=[sec.model_dump() for sec in report.sections],
                    references=[r.model_dump() for r in report.references],
                    review=review.model_dump() if review is not None else None,
                    removed_claims=report.removed_claims,
                    warnings=list(state.get("warnings", [])),
                )
            )
            await s.commit()
        return rid

    async def list_reports(self, limit: int = 50) -> list[tuple[ReportRow, Run, int]]:
        async with self.sessions() as s:
            query = (
                select(ReportRow, Run)
                .join(Run, col(Run.id) == col(ReportRow.run_id))
                .order_by(col(ReportRow.created_at).desc())
                .limit(limit)
            )
            rows = (await s.exec(query)).all()
            counts = dict(
                (
                    await s.exec(
                        select(SourceRow.run_id, func.count())
                        .where(SourceRow.keep == True)  # noqa: E712
                        .group_by(SourceRow.run_id)
                    )
                ).all()
            )
        return [(rep, run, counts.get(run.id, 0)) for rep, run in rows]

    async def get_report(
        self, report_id: str
    ) -> tuple[ReportRow, Run, list[SourceRow], list[ClaimRow]] | None:
        async with self.sessions() as s:
            rep = await s.get(ReportRow, report_id)
            if rep is None:
                return None
            run = await s.get(Run, rep.run_id)
            sources = (await s.exec(select(SourceRow).where(SourceRow.run_id == rep.run_id))).all()
            claims = (
                await s.exec(
                    select(ClaimRow).where(ClaimRow.run_id == rep.run_id).order_by(col(ClaimRow.id))
                )
            ).all()
        assert run is not None
        sources = sorted(sources, key=lambda r: int(r.id[1:]) if r.id[1:].isdigit() else 0)
        return rep, run, list(sources), list(claims)


def cited_report(rep: ReportRow) -> CitedReport:
    return CitedReport(
        title=rep.title,
        summary=rep.summary,
        sections=[DraftSection(**s) for s in rep.sections],
        references=[Reference(**r) for r in rep.references],
        removed_claims=rep.removed_claims,
    )


def seconds_between(a: datetime, b: datetime) -> float:
    return max(0.0, (b - a).total_seconds())
