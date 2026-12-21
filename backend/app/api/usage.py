"""GET /api/usage: Groq requests used today per model, and runs left per depth."""

import datetime as dt

from fastapi import APIRouter, Request

from app.schemas.api import ModelUsageOut, UsageOut
from app.services.quota import runs_left, usage_today

router = APIRouter(tags=["usage"])


@router.get("/usage", response_model=UsageOut)
async def get_usage(request: Request) -> UsageOut:
    state = request.app.state
    rows, tavily = await usage_today(state.settings, state.runs.deps.usage)
    return UsageOut(
        date=dt.datetime.now(dt.UTC).date().isoformat(),
        models=[ModelUsageOut(**vars(r)) for r in rows],
        tavily_credits_today=tavily,
        runs_left=runs_left(rows),
        replay_mode=state.settings.replay_mode,
    )
