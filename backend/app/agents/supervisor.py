"""S. Supervisor: decides both loops (docs/04-agents.md, agent S).

Code decides almost everything: loop caps, the review pass mark, and an LLM call budget per depth
(CALL_BUDGET_BY_DEPTH). When the budget would not cover another round plus the calls still needed
to finish, the loop stops with a warning.
The LLM is asked only for a borderline research-more request (D29): the Analyst wants more research,
the caps and budget allow it, but there is a single gap or the run is Quick.
Two nodes share this agent: after_analysis and after_review. Both write next_step, which
routing.py reads.
"""

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, get_deps
from app.core.config import (
    CALL_BUDGET_BY_DEPTH,
    CALLS_PER_REVISION,
    CALLS_TO_FINISH,
    Settings,
)
from app.graph.state import ResearchState
from app.schemas.agents import SupervisorDecision

AGENT = "supervisor"


def budget(state: ResearchState) -> int:
    return CALL_BUDGET_BY_DEPTH[state.get("depth", "quick")]


def research_round_cost(state: ResearchState) -> int:
    follow_ups = state["analysis"].follow_up_questions
    papers = any(q.needs_papers for q in follow_ups)
    return len(follow_ups) + int(papers) + 2  # researchers, papers, source evaluator, analyst


def research_decision(state: ResearchState, settings: Settings) -> tuple[str, str, bool, bool]:
    """(next_step, reason, ask_llm, is_warning)."""
    analysis = state["analysis"]
    rnd = state.get("research_round", 1)
    if not analysis.needs_more_research or not analysis.follow_up_questions:
        return "fact_check", "No important gaps left, moving on to fact-checking", False, False
    if rnd >= settings.max_research_rounds:
        reason = f"Research round cap ({settings.max_research_rounds}) reached, moving on"
        return "fact_check", reason, False, False
    used = state.get("llm_calls", 0)
    if used + research_round_cost(state) + CALLS_TO_FINISH > budget(state):
        reason = f"Skipped another research round: {used} of {budget(state)} LLM calls used"
        return "fact_check", reason, False, True
    borderline = len(analysis.gaps) <= 1 or state.get("depth", "quick") == "quick"
    reason = f"Researching {len(analysis.follow_up_questions)} follow-up questions"
    return "research_more", reason, borderline, False


def review_decision(state: ResearchState, settings: Settings) -> tuple[str, str, bool]:
    """(next_step, reason, is_warning)."""
    review = state["review"]
    revision = state.get("revision", 0)
    score = f"{review.overall:.2f}"
    if review.passed:
        return "publish", f"Review passed with {score}", False
    if revision >= settings.max_revisions:
        reason = (
            f"Review score {score} is below {settings.review_pass_score:.2f} after "
            f"{revision} revisions (the cap); publishing with this warning"
        )
        return "publish", reason, True
    used = state.get("llm_calls", 0)
    if used + CALLS_PER_REVISION + 1 > budget(state):
        reason = f"Review score {score}, but {used} of {budget(state)} LLM calls are used"
        return "publish", reason, True
    first_fix = review.fixes[0] if review.fixes else "general clarity"
    return "revise", f"Review score {score}, revising: {first_fix}", False


async def after_analysis(state: ResearchState, config: RunnableConfig) -> dict:
    settings = get_deps(config).settings
    async with AgentSpan(AGENT, config, instance="research") as span:
        next_step, reason, ask, warn = research_decision(state, settings)
        if ask:
            analysis = state["analysis"]
            out = await span.llm(
                SupervisorDecision,
                {
                    "goal": state["clarified_goal"].goal,
                    "gaps": "; ".join(analysis.gaps) or "none listed",
                    "follow_up_questions": "; ".join(q.text for q in analysis.follow_up_questions),
                    "research_round": state.get("research_round", 1),
                    "max_rounds": settings.max_research_rounds,
                    "llm_calls": state.get("llm_calls", 0),
                    "budget": budget(state),
                },
            )
            next_step = "research_more" if out.next == "research_more" else "fact_check"
            reason = out.reason
        if warn:
            span.warn(reason)
        else:
            span.log(reason)
        if next_step == "research_more":
            span.event(
                "loop",
                kind="research_more",
                round=state.get("research_round", 1) + 1,
                reason=reason,
            )
    return {"next_step": next_step, **span.bookkeeping()}


async def after_review(state: ResearchState, config: RunnableConfig) -> dict:
    settings = get_deps(config).settings
    async with AgentSpan(AGENT, config, instance="review") as span:
        next_step, reason, warn = review_decision(state, settings)
        if warn:
            span.warn(reason)
        else:
            span.log(reason)
        if next_step == "revise":
            span.event("loop", kind="revise", round=state.get("revision", 0) + 1, reason=reason)
    return {"next_step": next_step, **span.bookkeeping()}
