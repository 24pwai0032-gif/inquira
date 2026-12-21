"""API request and response models (docs/08-api-and-data.md)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.agents import ResearchPlan

Depth = Literal["quick", "standard", "deep"]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str


class RunCreate(BaseModel):
    question: str = Field(min_length=8, max_length=500)
    depth: Depth = "quick"
    audience: str = Field(default="", max_length=200)
    citation_style: Literal["apa", "ieee"] = "apa"
    auto_approve: bool = Field(default=False, description="Skip both pauses (evals, scripts)")
    replay: bool = Field(default=False, description="Serve a stored run instead (no API calls)")


class RunCreated(BaseModel):
    run_id: str
    status: str
    estimated_llm_calls: int
    replay: bool = False


class QuotaError(BaseModel):
    error: Literal["quota"] = "quota"
    message: str
    runs_left: dict[str, int]


class RunOut(BaseModel):
    id: str
    question: str
    depth: str
    audience: str
    citation_style: str
    status: str
    created_at: datetime
    finished_at: datetime | None
    total_tokens: int
    llm_calls: int
    duration_s: float
    error: str | None
    report_id: str | None
    pending: dict[str, Any] | None = Field(
        default=None, description='The pause the run waits on: {"type": "clarify", ...}'
    )
    plan: dict[str, Any] | None = None
    research_round: int = 0
    revision: int = 0
    warnings: list[str] = Field(default_factory=list)


class AnswersIn(BaseModel):
    answers: dict[str, str] | list[str] = Field(
        description='Answers by question index ({"0": "...", "1": "..."}) or as a list'
    )


class PlanIn(BaseModel):
    approved: bool = True
    plan: ResearchPlan | None = Field(default=None, description="Optional edited plan")


class SourceOut(BaseModel):
    id: str
    url: str
    title: str
    kind: str
    authors: list[str]
    year: int | None
    publisher: str | None
    snippet: str
    credibility: float
    relevance: float
    keep: bool
    reason: str


class ClaimOut(BaseModel):
    text: str
    source_ids: list[str]
    status: str
    note: str


class ReportSummary(BaseModel):
    id: str
    run_id: str
    title: str
    question: str
    depth: str
    created_at: datetime
    review_score: float | None
    sources: int


class ReportOut(BaseModel):
    id: str
    run_id: str
    title: str
    question: str
    depth: str
    created_at: datetime
    summary: str
    markdown: str
    sections: list[dict[str, Any]]
    references: list[dict[str, Any]]
    review: dict[str, Any] | None
    removed_claims: list[str]
    warnings: list[str]
    sources: list[SourceOut]
    claims: list[ClaimOut]


class ModelUsageOut(BaseModel):
    tier: str
    model: str
    requests: int
    limit: int
    tokens: int


class UsageOut(BaseModel):
    date: str
    models: list[ModelUsageOut]
    tavily_credits_today: int
    runs_left: dict[str, int]
    replay_mode: bool
