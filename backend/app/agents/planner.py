"""2. Planner: research brief, sub-questions with search queries, and the report outline.

Reads clarified_goal and depth. Writes plan. The plan review interrupt arrives in Phase 2 (D15).
"""

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, clean_model
from app.core.config import SUB_QUESTIONS_BY_DEPTH
from app.graph.state import ResearchState
from app.schemas.agents import ClarifiedGoal, OutlineSection, ResearchPlan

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
    return {"plan": plan, **span.bookkeeping()}
