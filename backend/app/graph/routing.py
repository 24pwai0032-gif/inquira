"""Routing decisions (deterministic code). Phase 1: fan-out. Phase 2: both loops and budget."""

from langgraph.types import Send

from app.graph.state import ResearchState, WebResearchTask


def fan_out_research(state: ResearchState) -> list[Send]:
    """One Web Researcher per sub-question, run in parallel (limited by max_concurrency)."""
    depth = state.get("depth", "quick")
    return [
        Send("web_researcher", WebResearchTask(sub_question=sq, depth=depth))
        for sq in state["plan"].sub_questions
    ]
