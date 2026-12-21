"""Server-sent events: a run's live stream, and the replay of a stored run."""

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Query, Request
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.services.replay import MAX_GAP_S, replay_events

router = APIRouter(tags=["stream"])
PING_S = 15


def to_sse(seq: int, event: dict) -> ServerSentEvent:
    return ServerSentEvent(
        id=str(seq), event=event["type"], data=json.dumps(event, ensure_ascii=False, default=str)
    )


@router.get("/runs/{run_id}/stream", response_class=EventSourceResponse)
async def run_stream(
    run_id: str,
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> EventSourceResponse:
    """Stored events first, then live ones. Reconnect with Last-Event-ID to skip what you have."""
    if await request.app.state.store.get_run(run_id) is None:
        raise HTTPException(404, f"No run {run_id}.")
    after = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0

    async def events() -> AsyncIterator[ServerSentEvent]:
        async for seq, event in request.app.state.runs.follow(run_id, after):
            yield to_sse(seq, event)

    return EventSourceResponse(events(), ping=PING_S)


@router.get("/replay/{run_id}/stream", response_class=EventSourceResponse)
async def replay_stream(
    run_id: str,
    request: Request,
    speed: float = Query(default=1.0, ge=0.1, le=20.0),
    max_gap: float = Query(default=MAX_GAP_S, ge=0.0, le=60.0),
) -> EventSourceResponse:
    """A stored run's events with their original timing (long gaps shortened). No API calls."""
    store = request.app.state.store
    if await store.get_run(run_id) is None or not await store.last_seq(run_id):
        raise HTTPException(404, f"No stored events for run {run_id}.")

    async def events() -> AsyncIterator[ServerSentEvent]:
        async for seq, event in replay_events(store, run_id, speed=speed, max_gap_s=max_gap):
            yield to_sse(seq, event)

    return EventSourceResponse(events(), ping=PING_S)
