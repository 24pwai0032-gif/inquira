"""Routing and Supervisor rules: both loops stop at their caps, and the call budget is respected."""

from pathlib import Path

import pytest

from app.agents.supervisor import research_decision, review_decision
from app.core.config import CALL_BUDGET_BY_DEPTH
from app.graph import routing
from app.schemas.agents import Analysis, ResearchPlan, Review, RubricScores, SubQuestion
from tests.fakes import make_settings


def sq(i: str, papers: bool = False) -> SubQuestion:
    return SubQuestion(id=i, text=f"{i}?", search_queries=["a", "b"], needs_papers=papers)


def analysis(more: bool = True, gaps: int = 2, follow_ups: int = 1) -> Analysis:
    return Analysis(
        themes=["t"],
        key_claims=[],
        contradictions=[],
        gaps=[f"gap {i}" for i in range(gaps)],
        follow_up_questions=[sq(f"F{i}") for i in range(1, follow_ups + 1)],
        needs_more_research=more,
    )


def review(x: float, pass_score: float = 0.75) -> Review:
    s = RubricScores(
        factual_accuracy=x, citation_accuracy=x, completeness=x, source_quality=x, clarity=x
    )
    return Review(scores=s, overall=x, passed=x >= pass_score, fixes=["Section A: fix"])


@pytest.fixture
def settings(tmp_path: Path):
    return make_settings(tmp_path)


PLAN = ResearchPlan(brief="b", sub_questions=[sq("Q1", True), sq("Q2"), sq("Q3")], outline=[])


def test_fan_out_sends_one_researcher_per_question_and_one_paper_task() -> None:
    sends = routing.fan_out_research({"plan": PLAN, "depth": "quick"})
    assert [s.node for s in sends] == ["web_researcher"] * 3 + ["paper_researcher"]
    assert [q.id for q in sends[-1].arg["sub_questions"]] == ["Q1"]


def test_fan_out_skips_papers_when_no_question_needs_them() -> None:
    plan = PLAN.model_copy(update={"sub_questions": [sq("Q1"), sq("Q2"), sq("Q3")]})
    assert [s.node for s in routing.fan_out_research({"plan": plan})] == ["web_researcher"] * 3


def test_research_more_round_uses_the_follow_up_questions() -> None:
    state = {"plan": PLAN, "analysis": analysis(follow_ups=2), "next_step": "research_more"}
    sends = routing.after_analysis(state)
    assert [s.arg["sub_question"].id for s in sends] == ["F1", "F2"]
    assert routing.after_analysis({**state, "next_step": "fact_check"}) == "fact_checker"


def test_after_clarifier_and_after_review() -> None:
    assert routing.after_clarifier({}) == "clarify_wait"
    assert routing.after_clarifier({"clarified_goal": object()}) == "planner"
    assert routing.after_review({"next_step": "revise"}) == "writer"
    assert routing.after_review({"next_step": "publish"}) == "publish"


def test_research_loop_stops_at_the_round_cap(settings) -> None:
    state = {"analysis": analysis(), "research_round": 1, "depth": "standard", "llm_calls": 10}
    assert research_decision(state, settings)[0] == "research_more"
    state["research_round"] = settings.max_research_rounds
    step, reason, ask, warn = research_decision(state, settings)
    assert (step, ask, warn) == ("fact_check", False, False) and "cap" in reason


def test_no_research_round_without_follow_ups(settings) -> None:
    state = {"analysis": analysis(follow_ups=0), "research_round": 1}
    assert research_decision(state, settings)[0] == "fact_check"


def test_research_loop_respects_the_call_budget(settings) -> None:
    state = {
        "analysis": analysis(),
        "research_round": 1,
        "depth": "standard",
        "llm_calls": CALL_BUDGET_BY_DEPTH["standard"] - 3,
    }
    step, reason, ask, warn = research_decision(state, settings)
    assert (step, ask, warn) == ("fact_check", False, True) and "LLM calls used" in reason


def test_supervisor_llm_only_for_borderline_requests(settings) -> None:
    base = {"research_round": 1, "llm_calls": 5}
    clear = {**base, "analysis": analysis(gaps=3), "depth": "standard"}
    assert research_decision(clear, settings)[2] is False
    one_gap = {**base, "analysis": analysis(gaps=1), "depth": "standard"}
    assert research_decision(one_gap, settings)[2] is True
    quick = {**base, "analysis": analysis(gaps=3), "depth": "quick"}
    assert research_decision(quick, settings)[2] is True


def test_revise_loop_stops_at_the_cap(settings) -> None:
    state = {"review": review(0.5), "revision": 0, "llm_calls": 10}
    assert review_decision(state, settings)[0] == "revise"
    state["revision"] = 1
    assert review_decision(state, settings)[0] == "revise"
    state["revision"] = settings.max_revisions
    step, reason, warn = review_decision(state, settings)
    assert (step, warn) == ("publish", True) and "cap" in reason


def test_passing_review_publishes(settings) -> None:
    assert review_decision({"review": review(0.8), "revision": 0}, settings) == (
        "publish",
        "Review passed with 0.80",
        False,
    )


def test_revision_respects_the_call_budget(settings) -> None:
    state = {"review": review(0.5), "revision": 0, "llm_calls": CALL_BUDGET_BY_DEPTH["quick"]}
    step, _, warn = review_decision(state, settings)
    assert (step, warn) == ("publish", True)


def test_zero_caps_turn_both_loops_off(tmp_path: Path) -> None:
    s = make_settings(tmp_path, max_research_rounds=0, max_revisions=0)
    assert research_decision({"analysis": analysis(), "research_round": 1}, s)[0] == "fact_check"
    assert review_decision({"review": review(0.1), "revision": 0}, s)[0] == "publish"
