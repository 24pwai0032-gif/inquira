"""Replay a stored run's events with their original timing and no API calls.

This is the pitch's safety net.

Gaps longer than max_gap_s (a person reading the plan, a rate-limit wait) are shortened so a replay
stays watchable; speed > 1 plays faster. Each event gets "replay": true.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

from app.db.store import RunStore

MAX_GAP_S = 3.0


async def replay_events(
    store: RunStore,
    run_id: str,
    *,
    speed: float = 1.0,
    max_gap_s: float = MAX_GAP_S,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> AsyncIterator[tuple[int, dict]]:
    previous = None
    for row in await store.events_after(run_id, 0):
        if previous is not None:
            gap = (row.created_at - previous).total_seconds() / max(speed, 0.1)
            await sleep(min(max(gap, 0.0), max_gap_s))
        previous = row.created_at
        yield row.seq, {**row.data, "replay": True}
