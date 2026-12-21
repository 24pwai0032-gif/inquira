import json

import pytest
from pydantic import BaseModel, ValidationError

from app.schemas import agents as s
from app.services.llm import inline_schema

OUTPUT_MODELS = [
    s.ClarifierOutput,
    s.ResearchPlan,
    s.ResearcherOutput,
    s.SourceEvalOutput,
    s.Analysis,
    s.FactCheckOutput,
    s.WriterOutput,
    s.CitationOutput,
    s.Review,
    s.SupervisorDecision,
]


def sub_question(i: int, queries: int = 2) -> dict:
    return {
        "id": f"Q{i}",
        "text": f"Question {i}?",
        "search_queries": [f"query {i}.{n}" for n in range(queries)],
        "needs_papers": False,
    }


@pytest.mark.parametrize("model", OUTPUT_MODELS, ids=lambda m: m.__name__)
def test_every_agent_schema_inlines_without_refs(model: type[BaseModel]) -> None:
    text = json.dumps(inline_schema(model))
    assert "$ref" not in text
    assert "$defs" not in text


def test_plan_needs_three_to_six_sub_questions() -> None:
    outline = [{"title": "A", "purpose": "p", "sub_question_ids": ["Q1"]}]
    s.ResearchPlan(brief="b", sub_questions=[sub_question(i) for i in range(3)], outline=outline)
    with pytest.raises(ValidationError):
        s.ResearchPlan(brief="b", sub_questions=[sub_question(1), sub_question(2)], outline=[])
    with pytest.raises(ValidationError):
        s.ResearchPlan(
            brief="b", sub_questions=[sub_question(i) for i in range(7)], outline=outline
        )


@pytest.mark.parametrize("count", [1, 5])
def test_sub_question_needs_two_to_four_queries(count: int) -> None:
    with pytest.raises(ValidationError):
        s.SubQuestion(**sub_question(1, queries=count))


def test_clarifier_asks_at_most_three_questions() -> None:
    with pytest.raises(ValidationError):
        s.ClarifierOutput(needs_clarification=True, questions=["a", "b", "c", "d"])


def test_scores_are_between_zero_and_one() -> None:
    with pytest.raises(ValidationError):
        s.SourceScore(id="S1", credibility=1.2, relevance=0.5, reason="r", keep=True)


def test_ranked_source_extends_source() -> None:
    ranked = s.RankedSource(
        id="S1",
        url="https://a.org",
        title="t",
        kind="web",
        snippet="x",
        credibility=0.9,
        relevance=0.8,
        reason="gov",
        keep=True,
    )
    assert isinstance(ranked, s.Source)
    assert ranked.authors == []
