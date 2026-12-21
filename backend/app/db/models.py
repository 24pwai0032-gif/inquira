"""SQLModel tables (docs/08-api-and-data.md).

run, source, claim, report and agent_event hold what the API serves; model_usage, llm_cache and
search_cache serve the LLM and search layers. LangGraph checkpoints live in their own file.
"""

import datetime as dt
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Column, Index
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(UTC)


class ModelUsage(SQLModel, table=True):
    """Daily counters per Groq model. Tavily credits are counted here too (model = "tavily")."""

    __tablename__ = "model_usage"

    model: str = Field(primary_key=True)
    date: dt.date = Field(primary_key=True)
    requests: int = 0
    tokens: int = 0


class LLMCache(SQLModel, table=True):
    __tablename__ = "llm_cache"

    key: str = Field(primary_key=True)
    model: str
    response: dict = Field(sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utcnow)


class SearchCache(SQLModel, table=True):
    """Search results by provider + query + depth, to save Tavily credits during development."""

    __tablename__ = "search_cache"

    key: str = Field(primary_key=True)
    provider: str
    response: dict = Field(sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utcnow)


# Run.status: running, awaiting_answers, awaiting_plan, writing, reviewing, done, failed, cancelled


class Run(SQLModel, table=True):
    __tablename__ = "run"

    id: str = Field(primary_key=True)
    question: str
    depth: str
    audience: str = ""
    citation_style: str = "apa"
    status: str = "running"
    created_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
    total_tokens: int = 0
    llm_calls: int = 0
    duration_s: float = 0.0  # time spent working, without the human pauses
    error: str | None = None
    report_id: str | None = None
    replay_of: str | None = None  # set when REPLAY_MODE served a stored run


class SourceRow(SQLModel, table=True):
    """A ranked source. S# ids restart in every run, so the key is (run_id, id) (D18)."""

    __tablename__ = "source"

    run_id: str = Field(primary_key=True, foreign_key="run.id")
    id: str = Field(primary_key=True)
    url: str
    title: str
    kind: str
    authors: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    year: int | None = None
    publisher: str | None = None
    snippet: str = ""
    credibility: float = 0.0
    relevance: float = 0.0
    keep: bool = True
    reason: str = ""


class ClaimRow(SQLModel, table=True):
    __tablename__ = "claim"

    id: int | None = Field(default=None, primary_key=True)
    run_id: str = Field(index=True, foreign_key="run.id")
    text: str
    source_ids: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    status: str
    note: str = ""


class ReportRow(SQLModel, table=True):
    __tablename__ = "report"

    id: str = Field(primary_key=True)
    run_id: str = Field(index=True, foreign_key="run.id")
    title: str
    summary: str
    markdown: str
    sections: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    references: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    review: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    removed_claims: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    warnings: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utcnow)


class AgentEvent(SQLModel, table=True):
    """Every event a run emitted, in order: the SSE stream replays these first."""

    __tablename__ = "agent_event"
    __table_args__ = (Index("ix_agent_event_run_seq", "run_id", "seq", unique=True),)

    id: int | None = Field(default=None, primary_key=True)
    run_id: str = Field(foreign_key="run.id")
    seq: int
    type: str
    agent: str | None = None
    data: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utcnow)
