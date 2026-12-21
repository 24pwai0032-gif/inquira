"""ResearchState (docs/03-architecture.md) plus the keys added in docs/DECISIONS.md.

Each agent returns only the keys it owns. Lists written by parallel nodes use add reducers.
"""

import operator
from typing import Annotated, Literal, TypedDict

from app.schemas.agents import (
    Analysis,
    CitedReport,
    ClarifiedGoal,
    DraftSection,
    Finding,
    RankedSource,
    ResearchPlan,
    Review,
    Source,
    SubQuestion,
    VerifiedClaim,
    WriterOutput,
)

Depth = Literal["quick", "standard", "deep"]


class ResearchState(TypedDict, total=False):
    # input
    run_id: str
    question: str
    depth: Depth
    audience: str
    citation_style: Literal["apa", "ieee"]
    auto_approve: bool  # skip both pauses: CLI --yes, evals, tests (D28)

    # 1. Clarifier
    clarifying_questions: list[str]
    user_answers: dict[str, str]
    clarified_goal: ClarifiedGoal

    # 2. Planner
    plan: ResearchPlan

    # 3-4. Researchers (parallel, so these lists use add reducers)
    findings: Annotated[list[Finding], operator.add]
    sources: Annotated[list[Source], operator.add]

    # 5. Source Evaluator. ranked_findings = findings with final S# ids (D14)
    ranked_sources: list[RankedSource]
    ranked_findings: list[Finding]

    # 6. Analyst
    analysis: Analysis
    research_round: int

    # 7. Fact-Checker
    verified_claims: list[VerifiedClaim]

    # 8. Writer. draft keeps the title and summary next to the sections (D22)
    draft: WriterOutput
    draft_sections: list[DraftSection]
    revision: int

    # 9. Citation Agent
    report: CitedReport

    # 10. Reviewer
    review: Review

    # Supervisor: where the run goes next (D29)
    next_step: Literal["research_more", "fact_check", "revise", "publish"]

    # bookkeeping
    tokens_used: Annotated[int, operator.add]
    llm_calls: Annotated[int, operator.add]
    warnings: Annotated[list[str], operator.add]


class WebResearchTask(TypedDict):
    """Payload a Web Researcher receives through Send: one sub-question."""

    sub_question: SubQuestion
    depth: Depth


class PaperResearchTask(TypedDict):
    """Payload the Paper Researcher receives through Send: every sub-question that needs papers."""

    sub_questions: list[SubQuestion]
    depth: Depth
