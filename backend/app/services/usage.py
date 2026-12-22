"""Daily usage counters per model (table model_usage).

Days are UTC dates. Tavily credits are stored with model = "tavily".
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy.dialects.sqlite import insert
from sqlmodel import select

from app.db.models import ModelUsage
from app.db.session import SessionFactory

TAVILY = "tavily"


def utc_today() -> date:
    return datetime.now(UTC).date()


@dataclass(frozen=True)
class DayUsage:
    requests: int = 0
    tokens: int = 0


class UsageTracker:
    def __init__(self, sessions: SessionFactory) -> None:
        self._sessions = sessions

    async def record(
        self, model: str, *, requests: int = 1, tokens: int = 0, day: date | None = None
    ) -> None:
        stmt = insert(ModelUsage).values(
            model=model, date=day or utc_today(), requests=requests, tokens=tokens
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["model", "date"],
            set_={
                "requests": ModelUsage.requests + stmt.excluded.requests,
                "tokens": ModelUsage.tokens + stmt.excluded.tokens,
            },
        )
        async with self._sessions() as session:
            await session.exec(stmt)
            await session.commit()

    async def set_requests(self, model: str, requests: int, *, day: date | None = None) -> None:
        """Overwrite the request count with the provider's own figure (D60)."""
        stmt = insert(ModelUsage).values(
            model=model, date=day or utc_today(), requests=requests, tokens=0
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["model", "date"], set_={"requests": stmt.excluded.requests}
        )
        async with self._sessions() as session:
            await session.exec(stmt)
            await session.commit()

    async def today(self, model: str, *, day: date | None = None) -> DayUsage:
        async with self._sessions() as session:
            row = await session.get(ModelUsage, (model, day or utc_today()))
        return DayUsage(row.requests, row.tokens) if row else DayUsage()

    async def all_today(self, *, day: date | None = None) -> dict[str, DayUsage]:
        async with self._sessions() as session:
            rows = await session.exec(
                select(ModelUsage).where(ModelUsage.date == (day or utc_today()))
            )
            return {r.model: DayUsage(r.requests, r.tokens) for r in rows.all()}
