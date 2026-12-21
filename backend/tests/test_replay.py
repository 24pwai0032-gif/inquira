"""Replay timing: original gaps, divided by speed, long gaps capped. No API calls."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlmodel import select

from app.db.models import AgentEvent, Run
from app.db.store import RunStore
from app.services.replay import replay_events
from tests.fakes import FakeLLMClient, make_services, make_settings


async def test_replay_keeps_gaps_divides_by_speed_and_caps_long_pauses(tmp_path: Path) -> None:
    services = await make_services(make_settings(tmp_path), FakeLLMClient(lambda r: None))
    store = RunStore(services.sessions)
    await store.create_run(Run(id="r_1", question="q", depth="quick"))
    for seq in (1, 2, 3):
        await store.add_event("r_1", seq, {"type": "agent_log", "message": str(seq)})
    start = datetime(2026, 12, 21, 12, 0, 0, tzinfo=UTC)
    offsets = {1: 0.0, 2: 2.0, 3: 62.0}  # a 2 s step, then a minute reading the plan
    async with services.sessions() as s:
        for row in (await s.exec(select(AgentEvent))).all():
            row.created_at = start + timedelta(seconds=offsets[row.seq])
            s.add(row)
        await s.commit()

    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    events = [e async for e in replay_events(store, "r_1", speed=2.0, max_gap_s=3.0, sleep=sleep)]
    assert [seq for seq, _ in events] == [1, 2, 3]
    assert all(data["replay"] is True for _, data in events)
    assert slept == [1.0, 3.0]
    await services.close()
