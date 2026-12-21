from pathlib import Path

import pytest

from app.services.usage import TAVILY
from app.tools.types import RawResult
from tests.fakes import FakeTavily, ScriptedLLMClient, make_services, make_settings, result


@pytest.fixture
async def services(tmp_path: Path):
    created = []

    async def _make(tavily: FakeTavily | None, *, cache: bool = True, ddg=None):
        s = await make_services(
            make_settings(tmp_path), ScriptedLLMClient(), tavily=tavily, cache=cache
        )
        if ddg is not None:
            s.deps.search.ddg = ddg
        created.append(s)
        return s

    yield _make
    for s in created:
        await s.close()


async def test_tavily_results_are_returned_cached_and_counted(services) -> None:
    tavily = FakeTavily()
    s = await services(tavily)
    first = await s.deps.search.search("solar pakistan", "quick")
    again = await s.deps.search.search("solar pakistan", "quick")
    assert first == again and first[0].provider == "tavily"
    assert tavily.calls == [("solar pakistan", "basic")]
    assert (await s.deps.usage.today(TAVILY)).requests == 1


async def test_deep_runs_use_advanced_search(services) -> None:
    tavily = FakeTavily()
    s = await services(tavily)
    await s.deps.search.search("q", "deep")
    assert tavily.calls == [("q", "advanced")]
    assert (await s.deps.usage.today(TAVILY)).requests == 2


async def test_tavily_failure_falls_back_to_duckduckgo_and_stays_off(services) -> None:
    tavily = FakeTavily()
    tavily.fail = True
    ddg_queries: list[str] = []

    async def ddg(query: str, max_results: int) -> list[RawResult]:
        ddg_queries.append(query)
        return [
            RawResult(url="https://ddg.example/a", title="t", content="c", provider="duckduckgo")
        ]

    s = await services(tavily, ddg=ddg)
    out = await s.deps.search.search("one", "quick")
    await s.deps.search.search("two", "quick")
    assert out[0].provider == "duckduckgo"
    assert len(tavily.calls) == 1  # not retried after the first failure
    assert ddg_queries == ["one", "two"]


async def test_duckduckgo_failure_returns_no_results(services) -> None:
    async def broken(query: str, max_results: int) -> list[RawResult]:
        raise RuntimeError("ratelimited")

    s = await services(None, ddg=broken)
    assert await s.deps.search.search("x", "quick") == []


async def test_max_results_respected(services) -> None:
    tavily = FakeTavily(lambda q: [result(f"https://e.org/{i}") for i in range(9)])
    s = await services(tavily)
    assert len(await s.deps.search.search("q", "quick")) == 5


def test_file_tags_are_stripped_from_titles() -> None:
    from app.agents.web_researcher import clean_title

    assert clean_title("[PDF] Effectiveness of EV subsidies") == "Effectiveness of EV subsidies"
    assert clean_title("[S1] stays") == "[S1] stays"
