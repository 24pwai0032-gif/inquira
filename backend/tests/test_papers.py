"""Paper tools: Semantic Scholar (HTTP mocked with respx), arXiv (client stubbed), PaperService."""

import datetime as dt
from pathlib import Path
from types import SimpleNamespace

import httpx
import respx

from app.db.session import init_db, make_engine, make_session_factory
from app.services.cache import SearchResultCache
from app.tools import arxiv as arxiv_tool
from app.tools.papers import PaperService
from app.tools.semantic_scholar import S2_SEARCH_URL, s2_search
from tests.fakes import make_settings, paper

S2_BODY = {
    "data": [
        {
            "title": "AI tutoring  at scale",
            "abstract": "We ran a trial with 1,200 students.",
            "authors": [{"name": "Ayesha Khan"}, {"name": None}],
            "year": 2023,
            "citationCount": 41,
            "url": "https://www.semanticscholar.org/paper/abc",
            "venue": "",
        },
        {"title": "No abstract", "abstract": None, "url": "https://x"},
    ]
}


@respx.mock
async def test_semantic_scholar_retries_one_429_then_maps_papers() -> None:
    route = respx.get(S2_SEARCH_URL).mock(
        side_effect=[httpx.Response(429), httpx.Response(200, json=S2_BODY)]
    )
    waits: list[float] = []

    async def sleep(s: float) -> None:
        waits.append(s)

    papers = await s2_search("ai tutors", 5, api_key="k", sleep=sleep)
    assert route.call_count == 2 and waits == [2.0]
    assert route.calls[0].request.headers["x-api-key"] == "k"
    assert len(papers) == 1
    p = papers[0]
    assert (p.title, p.authors, p.year, p.citations, p.venue) == (
        "AI tutoring at scale",
        ["Ayesha Khan"],
        2023,
        41,
        None,
    )


@respx.mock
async def test_semantic_scholar_gives_up_after_the_second_429() -> None:
    respx.get(S2_SEARCH_URL).mock(return_value=httpx.Response(429))

    async def sleep(s: float) -> None:
        return None

    try:
        await s2_search("q", 5, sleep=sleep)
    except httpx.HTTPStatusError as exc:
        assert exc.response.status_code == 429
    else:
        raise AssertionError("expected an error")


async def test_arxiv_results_are_mapped(monkeypatch) -> None:
    row = SimpleNamespace(
        entry_id="http://arxiv.org/abs/2401.00001v2",
        title="Tutoring\n  with LLMs",
        summary="An  abstract.",
        authors=[SimpleNamespace(name="A. Author")],
        published=dt.datetime(2024, 1, 2),
        journal_ref=None,
    )
    seen = {}

    class FakeClient:
        def results(self, search):
            seen["query"], seen["max"] = search.query, search.max_results
            return iter([row])

    monkeypatch.setattr(arxiv_tool, "_get_client", lambda page_size: FakeClient())
    papers = await arxiv_tool.arxiv_search("llm tutors", 3)
    assert seen == {"query": "all:llm AND all:tutors", "max": 3}
    assert papers[0].url == "https://arxiv.org/abs/2401.00001v2"
    assert (papers[0].title, papers[0].abstract, papers[0].year, papers[0].venue) == (
        "Tutoring with LLMs",
        "An abstract.",
        2024,
        "arXiv",
    )


async def test_paper_service_caches_and_survives_a_failing_provider(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    engine = make_engine(settings.database_path)
    await init_db(engine)
    calls = []

    async def good(query: str, limit: int):
        calls.append(query)
        return [paper(1), paper(2)][:limit]

    async def broken(query: str, limit: int):
        raise httpx.ConnectError("offline")

    service = PaperService(
        SearchResultCache(make_session_factory(engine), enabled=True),
        arxiv=good,
        semantic_scholar=broken,
    )
    try:
        first = await service.search("q", 5)
        second = await service.search("q", 5)
    finally:
        await engine.dispose()
    assert [p.title for p in first] == [p.title for p in second] == ["A study 1", "A study 2"]
    assert calls == ["q"]  # second search came from the cache


async def test_a_failing_provider_is_skipped_for_a_while(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    engine = make_engine(settings.database_path)
    await init_db(engine)
    tries, now = [], [0.0]

    async def flaky(query: str, limit: int):
        tries.append(query)
        raise httpx.ConnectError("429")

    async def good(query: str, limit: int):
        return [paper(1)]

    service = PaperService(
        SearchResultCache(make_session_factory(engine), enabled=False),
        arxiv=good,
        semantic_scholar=flaky,
        clock=lambda: now[0],
    )
    try:
        await service.search("a")
        await service.search("b")  # still cooling down: not tried
        now[0] += 601
        await service.search("c")
    finally:
        await engine.dispose()
    assert tries == ["a", "c"]


def test_arxiv_query_needs_every_key_term() -> None:
    q = arxiv_tool.build_query("What are the health effects of micro-plastics on humans?")
    assert q == "all:health AND all:effects AND all:micro-plastics AND all:humans"
    assert arxiv_tool.build_query("ev subsidies adoption china evidence") == (
        "all:ev AND all:subsidies AND all:adoption AND all:china"
    )
