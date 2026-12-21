"""SQLModel tables (docs/08-api-and-data.md).

Phase 1 adds the tables the LLM layer needs: model_usage, llm_cache and search_cache.
Run, Source, Claim, Report and AgentEvent land with the API in Phase 3.
"""

import datetime as dt
from datetime import UTC, datetime

from sqlalchemy import JSON, Column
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
