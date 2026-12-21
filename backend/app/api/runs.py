"""Runs: start, read, answer the Clarifier, approve or edit the plan, cancel."""

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from app.graph.runner import RunConflict, RunManager
from app.schemas.api import AnswersIn, PlanIn, QuotaError, RunCreate, RunCreated, RunOut
from app.services.quota import estimated_calls, runs_left, usage_today

router = APIRouter(prefix="/runs", tags=["runs"])


def manager(request: Request) -> RunManager:
    return request.app.state.runs


@router.post(
    "",
    status_code=201,
    response_model=RunCreated,
    responses={429: {"model": QuotaError, "description": "Not enough Groq quota left today"}},
)
async def create_run(body: RunCreate, request: Request) -> Any:
    state = request.app.state
    if state.settings.replay_mode or body.replay:
        stored = await state.store.latest_done_run(body.depth)
        if stored is None:
            raise HTTPException(404, "There is no finished run to replay yet.")
        return RunCreated(run_id=stored.id, status="replay", estimated_llm_calls=0, replay=True)
    if not state.settings.has_groq_key:
        raise HTTPException(503, "GROQ_API_KEY is not set on the server.")

    rows, _ = await usage_today(state.settings, state.runs.deps.usage)
    left = runs_left(rows)
    if left[body.depth] < 1:
        hint = "Try replay mode." if body.depth == "quick" else "Try Quick or replay mode."
        error = QuotaError(
            message=f"Not enough Groq requests left today for a {body.depth.title()} run. {hint}",
            runs_left=left,
        )
        return JSONResponse(status_code=429, content=error.model_dump())

    run = await manager(request).start(
        question=body.question.strip(),
        depth=body.depth,
        audience=body.audience.strip(),
        citation_style=body.citation_style,
        estimated_llm_calls=estimated_calls(body.depth),
        auto_approve=body.auto_approve,
    )
    return RunCreated(
        run_id=run.id, status=run.status, estimated_llm_calls=estimated_calls(body.depth)
    )


async def run_out(request: Request, run_id: str) -> RunOut:
    run = await request.app.state.store.get_run(run_id)
    if run is None:
        raise HTTPException(404, f"No run {run_id}.")
    pending, values = await manager(request).pending(run_id)
    plan = values.get("plan")
    return RunOut(
        **run.model_dump(exclude={"replay_of"}),
        pending=pending,
        plan=plan.model_dump() if plan is not None else None,
        research_round=values.get("research_round", 0),
        revision=values.get("revision", 0),
        warnings=values.get("warnings", []),
    )


@router.get("/{run_id}", response_model=RunOut)
async def get_run(run_id: str, request: Request) -> RunOut:
    return await run_out(request, run_id)


async def resume(request: Request, run_id: str, expected: str, payload: Any) -> RunOut:
    try:
        await manager(request).resume(run_id, expected, payload)
    except KeyError as exc:
        raise HTTPException(404, f"No run {run_id}.") from exc
    except RunConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return await run_out(request, run_id)


@router.post("/{run_id}/answers", response_model=RunOut)
async def answer_questions(run_id: str, body: AnswersIn, request: Request) -> RunOut:
    pending, _ = await manager(request).pending(run_id)
    if not pending or pending.get("type") != "clarify":
        raise HTTPException(409, "This run is not waiting for answers.")
    questions: list[str] = pending.get("questions", [])
    if isinstance(body.answers, list):
        answers = list(body.answers)
    else:
        answers = [
            body.answers.get(str(i), body.answers.get(q, "")) for i, q in enumerate(questions)
        ]
    return await resume(request, run_id, "awaiting_answers", answers)


@router.post("/{run_id}/plan", response_model=RunOut)
async def review_plan(run_id: str, body: PlanIn, request: Request) -> RunOut:
    if body.plan is not None:
        payload: dict[str, Any] = {"plan": body.plan.model_dump()}
    elif body.approved:
        payload = {"approved": True}
    else:
        raise HTTPException(422, "Send approved: true, or an edited plan.")
    return await resume(request, run_id, "awaiting_plan", payload)


@router.post("/{run_id}/cancel", response_model=RunOut)
async def cancel_run(run_id: str, request: Request) -> RunOut:
    try:
        await manager(request).cancel(run_id)
    except KeyError as exc:
        raise HTTPException(404, f"No run {run_id}.") from exc
    except RunConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return await run_out(request, run_id)
