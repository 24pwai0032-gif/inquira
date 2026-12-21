"""Agent output models from docs/04-agents.md (Pydantic v2).

Field descriptions are sent to the model as part of the JSON schema, so keep them short and useful.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

_TAG = re.compile(r"</?[a-zA-Z][^<>]*>")


class ClarifiedGoal(BaseModel):
    goal: str = Field(description="One paragraph: what the report must answer")
    audience: str
    scope_in: list[str]
    scope_out: list[str]
    time_frame: str | None = None
    region: str | None = None


class ClarifierOutput(BaseModel):
    needs_clarification: bool
    questions: list[str] = Field(default_factory=list, max_length=3)
    clarified_goal: ClarifiedGoal | None = Field(
        default=None, description="Set when needs_clarification is false"
    )


class OutlineSection(BaseModel):
    title: str
    purpose: str
    sub_question_ids: list[str]


class SubQuestion(BaseModel):
    id: str = Field(description='"Q1", "Q2", ... (follow-ups use "F1", "F2", ...)')
    text: str
    search_queries: list[str] = Field(
        min_length=2, max_length=4, description="Broad first, then narrow"
    )
    needs_papers: bool


class ResearchPlan(BaseModel):
    brief: str
    sub_questions: list[SubQuestion] = Field(min_length=3, max_length=6)
    outline: list[OutlineSection]


class Source(BaseModel):
    id: str = Field(description='Temporary "tmp-..." until the Source Evaluator assigns "S1".."Sn"')
    url: str
    title: str
    kind: Literal["web", "paper"]
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    publisher: str | None = None
    snippet: str

    @field_validator("title")
    @classmethod
    def _plain_title(cls, title: str) -> str:
        """Search results sometimes carry HTML in titles ("Gaps<sup>1</sup>"): keep the text."""
        return " ".join(_TAG.sub("", title).split()) or title


class Finding(BaseModel):
    sub_question_id: str
    claim: str
    source_ids: list[str]
    quote: str = Field(description="Short supporting text copied from the source, under 40 words")


class ResearcherOutput(BaseModel):
    findings: list[Finding]


class SourceScore(BaseModel):
    id: str
    credibility: float = Field(ge=0, le=1)
    relevance: float = Field(ge=0, le=1)
    reason: str
    keep: bool


class SourceEvalOutput(BaseModel):
    """What the Source Evaluator LLM returns."""

    scores: list[SourceScore]


class RankedSource(Source):
    """What code builds: Source plus its score, with the final S# id."""

    credibility: float = Field(ge=0, le=1)
    relevance: float = Field(ge=0, le=1)
    reason: str
    keep: bool


class Analysis(BaseModel):
    themes: list[str]
    key_claims: list[Finding]
    contradictions: list[str]
    gaps: list[str]
    follow_up_questions: list[SubQuestion] = Field(default_factory=list)
    needs_more_research: bool


class VerifiedClaim(BaseModel):
    claim: str
    source_ids: list[str]
    status: Literal["supported", "weak", "unsupported"]
    note: str


class FactCheckOutput(BaseModel):
    claims: list[VerifiedClaim]


class DraftSection(BaseModel):
    title: str
    markdown: str = Field(description="Section body with [S#] citation markers after each claim")


class WriterOutput(BaseModel):
    title: str
    summary: str
    sections: list[DraftSection]


class Reference(BaseModel):
    id: str
    formatted: str


class FixedSentence(BaseModel):
    section_title: str
    original: str
    fixed: str


class CitationOutput(BaseModel):
    """What the Citation Agent LLM returns."""

    fixed_sentences: list[FixedSentence]
    removed_sentences: list[str]
    references: list[Reference]


class CitationFixes(BaseModel):  # what the Citation Agent's LLM returns (D30, D59)
    fixed_sentences: list[FixedSentence]
    removed_sentences: list[str] = Field(default_factory=list)
    kept_sentences: list[str] = Field(default_factory=list)  # framing, not a factual claim


class CitedReport(BaseModel):
    """What code builds after applying CitationOutput."""

    title: str
    summary: str
    sections: list[DraftSection]
    references: list[Reference]
    removed_claims: list[str] = Field(default_factory=list)


class RubricScores(BaseModel):
    factual_accuracy: float = Field(ge=0, le=1)
    citation_accuracy: float = Field(ge=0, le=1)
    completeness: float = Field(ge=0, le=1)
    source_quality: float = Field(ge=0, le=1)
    clarity: float = Field(ge=0, le=1)


class Review(BaseModel):
    scores: RubricScores
    overall: float = Field(ge=0, le=1)
    passed: bool
    fixes: list[str]


class SupervisorDecision(BaseModel):
    next: Literal["research_more", "continue"]
    reason: str
