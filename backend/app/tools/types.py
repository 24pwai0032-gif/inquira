"""Shared types for search tools."""

from typing import Literal

from pydantic import BaseModel


class RawResult(BaseModel):
    """One search hit, before it becomes a Source."""

    url: str
    title: str
    content: str
    score: float | None = None
    provider: Literal["tavily", "duckduckgo"]
