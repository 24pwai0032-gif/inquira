"""Routing (deterministic code). The Supervisor nodes write next_step; these functions read it.

- after_clarifier: pause for answers, or go on to the Planner
- fan_out_research: one Web Researcher per sub-question plus one Paper Researcher for the
  sub-questions that need papers; in a research-more round, the Analyst's follow-up questions
- after_analysis: another research round, or the Fact-Checker
- after_review: back to the Writer, or Publish
"""

from langgraph.types import Send

from app.graph.state import PaperResearchTask, ResearchState, WebResearchTask
from app.schemas.agents import SubQuestion


def after_clarifier(state: ResearchState) -> str:
    return "planner" if state.get("clarified_goal") is not None else "clarify_wait"


def research_questions(state: ResearchState) -> list[SubQuestion]:
    if state.get("next_step") == "research_more":
        return state["analysis"].follow_up_questions
    return state["plan"].sub_questions


def fan_out_research(state: ResearchState) -> list[Send]:
    depth = state.get("depth", "quick")
    questions = research_questions(state)
    sends = [
        Send("web_researcher", WebResearchTask(sub_question=q, depth=depth)) for q in questions
    ]
    if papers := [q for q in questions if q.needs_papers]:
        sends.append(Send("paper_researcher", PaperResearchTask(sub_questions=papers, depth=depth)))
    return sends


def after_analysis(state: ResearchState) -> list[Send] | str:
    if state.get("next_step") == "research_more" and state["analysis"].follow_up_questions:
        return fan_out_research(state)
    return "fact_checker"


def after_review(state: ResearchState) -> str:
    return "writer" if state.get("next_step") == "revise" else "publish"
