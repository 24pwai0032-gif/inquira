"""2. Planner: research brief, sub-questions with search queries, and the report outline.

Reads clarified_goal and depth. Writes plan.
review_plan is the second human pause (a separate node, D15): the user approves the plan or sends
an edited one, which replaces it after the same checks.
"""

from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt
from pydantic import ValidationError

from app.agents.base import AgentSpan, clean_model
from app.core.config import SUB_QUESTIONS_BY_DEPTH
from app.graph.state import ResearchState
from app.schemas.agents import ClarifiedGoal, OutlineSection, ResearchPlan
from app.services.events import emit

AGENT = "planner"
SYSTEM_SECTIONS = {"introduction", "references", "summary", "conclusion"}


def goal_text(goal: ClarifiedGoal) -> str:
    lines = [goal.goal, f"Audience: {goal.audience}"]
    if goal.scope_in:
        lines.append("In scope: " + "; ".join(goal.scope_in))
    if goal.scope_out:
        lines.append("Out of scope: " + "; ".join(goal.scope_out))
    if goal.time_frame:
        lines.append(f"Time frame: {goal.time_frame}")
    if goal.region:
        lines.append(f"Region: {goal.region}")
    return "\n".join(lines)


def normalise_plan(plan: ResearchPlan, max_sub_questions: int) -> ResearchPlan:
    """Cap sub-questions to the depth, make ids unique, and keep the outline consistent."""
    subs = plan.sub_questions[:max_sub_questions]
    ids = [s.id for s in subs]
    if len(set(ids)) != len(ids):
        subs = [s.model_copy(update={"id": f"Q{i}"}) for i, s in enumerate(subs, start=1)]
    known = {s.id for s in subs}

    outline = [
        OutlineSection(
            title=sec.title,
            purpose=sec.purpose,
            sub_question_ids=[i for i in sec.sub_question_ids if i in known],
        )
        for sec in plan.outline
        if sec.title.strip().lower() not in SYSTEM_SECTIONS
    ]
    if not outline:
        outline = [
            OutlineSection(title=s.text, purpose=s.text, sub_question_ids=[s.id]) for s in subs
        ]
    return ResearchPlan(brief=plan.brief, sub_questions=subs, outline=outline)


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    depth = state.get("depth", "quick")
    async with AgentSpan(AGENT, config) as span:
        plan = await span.llm(
            ResearchPlan,
            {"clarified_goal": goal_text(state["clarified_goal"]), "depth": depth},
        )
        plan = normalise_plan(clean_model(plan), SUB_QUESTIONS_BY_DEPTH[depth])
        span.log(
            f"Planned {len(plan.sub_questions)} sub-questions and {len(plan.outline)} sections"
        )
        span.event("plan_ready", plan=plan.model_dump())
    return {"plan": plan, **span.bookkeeping()}


def edited_plan(payload: Any) -> dict | None:
    """The edited plan in a resume payload, or None when the user simply approved."""
    if isinstance(payload, dict) and isinstance(payload.get("plan"), dict):
        return payload["plan"]
    return None


async def review_plan(state: ResearchState) -> dict:
    """Human pause 2 (D15). Resume with True / {"approved": true} or {"plan": {...}}."""
    if state.get("auto_approve"):
        return {}
    plan = state["plan"]
    payload = interrupt({"type": "plan_review", "plan": plan.model_dump()})
    raw = edited_plan(payload)
    if raw is None:
        return {}
    try:
        new = ResearchPlan.model_validate(raw)
    except ValidationError as exc:
        message = f"Edited plan was not valid ({exc.error_count()} problems); kept the original"
        emit("warning", agent=AGENT, message=message)
        return {"warnings": [f"{AGENT}: {message}"]}
    depth = state.get("depth", "quick")
    return {"plan": normalise_plan(new, max(SUB_QUESTIONS_BY_DEPTH[depth], 6))}
