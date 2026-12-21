"""Events raised inside an agent carry its name, even when a shared service raises them."""

import asyncio

import pytest

import app.services.events as events
from app.services.events import agent_context, emit


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    out: list[dict] = []
    monkeypatch.setattr(events, "get_stream_writer", lambda: out.append)
    return out


def test_events_inside_an_agent_name_it(captured: list[dict]) -> None:
    emit("rate_limited", model="m", wait_s=3.0)
    with agent_context({"agent": "web_researcher", "instance": "Q2"}):
        emit("rate_limited", model="m", wait_s=3.0)
        emit("warning", agent="citation", message="explicit agent wins")
    emit("warning", message="after")
    assert "agent" not in captured[0] and "agent" not in captured[3]
    assert captured[1]["agent"] == "web_researcher" and captured[1]["instance"] == "Q2"
    assert captured[2]["agent"] == "citation"


async def test_parallel_agents_never_mix_up_their_names(captured: list[dict]) -> None:
    async def researcher(sq: str, delay: float) -> None:
        with agent_context({"agent": "web_researcher", "instance": sq}):
            await asyncio.sleep(delay)
            emit("agent_log", message=sq)

    await asyncio.gather(researcher("Q1", 0.02), researcher("Q2", 0.0), researcher("Q3", 0.01))
    assert all(e["instance"] == e["message"] for e in captured)
    assert len(captured) == 3


async def test_paper_cooldown_warns_once_for_parallel_failures(
    captured: list[dict], tmp_path
) -> None:
    import httpx

    from app.db.session import init_db, make_engine, make_session_factory
    from app.services.cache import SearchResultCache
    from app.tools.papers import PaperService
    from tests.fakes import make_settings

    engine = make_engine(make_settings(tmp_path).database_path)
    await init_db(engine)

    async def rate_limited(query: str, limit: int):
        await asyncio.sleep(0.01)
        raise httpx.HTTPStatusError("429", request=None, response=None)  # type: ignore[arg-type]

    async def nothing(query: str, limit: int):
        return []

    service = PaperService(
        SearchResultCache(make_session_factory(engine), enabled=False),
        arxiv=nothing,
        semantic_scholar=rate_limited,
    )
    try:
        await asyncio.gather(*(service.search(q) for q in ("a", "b", "c")))
    finally:
        await engine.dispose()
    warnings = [e for e in captured if e["type"] == "warning"]
    assert len(warnings) == 1 and "semantic_scholar" in warnings[0]["message"]
