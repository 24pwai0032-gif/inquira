"""Shared types for search and paper tools."""

from typing import Literal

from pydantic import BaseModel, Field


class RawResult(BaseModel):
    """One search hit, before it becomes a Source."""

    url: str
    title: str
    content: str
    score: float | None = None
    provider: Literal["tavily", "duckduckgo"]


class Paper(BaseModel):
    """One paper from arXiv or Semantic Scholar, before it becomes a Source."""

    url: str
    title: str
    abstract: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    citations: int | None = None
    provider: Literal["arxiv", "semantic_scholar"]
