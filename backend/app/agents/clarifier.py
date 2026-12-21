"""1. Clarifier: is the question clear enough to research well?

- First call: either a full ClarifiedGoal, or 1 to 3 short questions for the user.
- If there are questions, the run pauses in wait_for_answers (a separate node, D15) and comes
  back here once with the answers; the second call builds the goal.
- auto_approve (CLI --yes, evals): the model is told nobody will answer, so it picks defaults.
Writes clarifying_questions, clarified_goal (wait_for_answers writes user_answers).
"""

from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from app.agents.base import AgentSpan, clean_model, clean_text, plural
from app.graph.state import ResearchState
from app.schemas.agents import ClarifiedGoal, ClarifierOutput

AGENT = "clarifier"
MAX_QUESTIONS = 3
NO_ANSWERS = "None yet."
NOBODY_ANSWERS = (
    "Nobody can answer questions for this run. Do not ask any: choose sensible defaults "
    "and write the clarified goal now."
)


def answers_text(answers: dict[str, str] | None, auto: bool) -> str:
    if answers:
        return "\n".join(f"- {q} {a}" for q, a in answers.items())
    # answers == {}: the user skipped the questions, which is the same as nobody answering
    return NOBODY_ANSWERS if auto or answers is not None else NO_ANSWERS


def fallback_goal(state: ResearchState) -> ClarifiedGoal:
    """Used when the model will not produce a goal: the question itself, plus any answers."""
    answers = state.get("user_answers") or {}
    extra = " ".join(a for a in answers.values() if a)
    return ClarifiedGoal(
        goal=f"{state['question']} {extra}".strip(),
        audience=state.get("audience") or "general readers",
        scope_in=[],
        scope_out=[],
    )


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    answers = state.get("user_answers")
    auto = bool(state.get("auto_approve"))
    async with AgentSpan(AGENT, config) as span:
        out = await span.llm(
            ClarifierOutput,
            {
                "question": state["question"],
                "depth": state.get("depth", "quick"),
                "audience": state.get("audience") or "not given",
                "answers": answers_text(answers, auto),
            },
        )
        questions = [q.strip() for q in out.questions if q.strip()][:MAX_QUESTIONS]
        if out.needs_clarification and questions and answers is None and not auto:
            questions = [clean_text(q) for q in questions]
            span.event("clarify_needed", questions=questions)
            span.log(f"Asked {plural(len(questions), 'short question')} before planning")
            return {"clarifying_questions": questions, **span.bookkeeping()}

        if out.clarified_goal is None:
            message = "No research goal came back; using the question as the goal"
            span.log(message) if auto else span.warn(message)
            goal = fallback_goal(state)
        else:
            goal = clean_model(out.clarified_goal)
        span.log(f"Goal: {goal.goal}")
    return {"clarified_goal": goal, **span.bookkeeping()}


def normalise_answers(payload: Any, questions: list[str]) -> dict[str, str]:
    """Accept {question: answer}, a list of answers in order, or one free-text answer."""
    if isinstance(payload, dict):
        raw = payload.get("answers", payload)
        if isinstance(raw, dict):
            return {str(k): str(v).strip() for k, v in raw.items() if str(v).strip()}
        payload = raw
    if isinstance(payload, list):
        return {
            q: str(a).strip() for q, a in zip(questions, payload, strict=False) if str(a).strip()
        }
    if isinstance(payload, str) and payload.strip():
        return {"Answer:": payload.strip()}
    return {}


async def wait_for_answers(state: ResearchState) -> dict:
    """Human pause 1 (D15): no LLM call here, so resuming repeats nothing."""
    questions = state.get("clarifying_questions", [])
    payload = interrupt({"type": "clarify", "questions": questions})
    return {"user_answers": normalise_answers(payload, questions)}
