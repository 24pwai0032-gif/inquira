"""Fakes for unit tests: no test may call Groq, Tavily or DuckDuckGo."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.db.session import init_db, make_engine, make_session_factory
from app.services.cache import LLMResponseCache, SearchResultCache
from app.services.container import Deps, Services
from app.services.llm import LLMRequest, LLMResponse, LLMService
from app.services.usage import UsageTracker
from app.tools.papers import PaperService
from app.tools.search import SearchService
from app.tools.types import Paper, RawResult

Handler = Callable[[LLMRequest], LLMResponse | Exception]


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "groq_api_key": "gsk_test",
        "model_large": "openai/gpt-oss-120b",
        "model_medium": "openai/gpt-oss-20b",
        "model_small": "qwen/qwen3.8-27b",
        "database_url": f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        "rpm_large": 100,
        "rpm_medium": 100,
        "rpm_small": 100,
        "tpm_large": 100_000,
        "tpm_medium": 100_000,
        "tpm_small": 100_000,
        "max_prompt_tokens": 20_000,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def schema_name(request: LLMRequest) -> str:
    fmt = request.response_format
    if fmt.get("type") == "json_schema":
        return fmt["json_schema"]["name"]
    # json_object mode: the schema is in the prompt; its own title comes after the nested ones
    titles = re.findall(r'"title":"(\w+)"', request.messages[-1]["content"])
    return titles[-1] if titles else "unknown"


def prompt_text(request: LLMRequest) -> str:
    return "\n".join(m["content"] for m in request.messages)


def reply(payload: dict | str, tokens: int = 100) -> LLMResponse:
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return LLMResponse(content=content, input_tokens=tokens // 2, output_tokens=tokens // 2)


class FakeLLMClient:
    """Answers each request with handler(request). An Exception result is raised."""

    def __init__(self, handler: Handler) -> None:
        self.handler = handler
        self.requests: list[LLMRequest] = []

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        result = self.handler(request)
        if isinstance(result, Exception):
            raise result
        return result


class ScriptedLLMClient(FakeLLMClient):
    """Returns the scripted results in order."""

    def __init__(self, *results: LLMResponse | Exception) -> None:
        self._results = list(results)
        super().__init__(lambda _req: self._results.pop(0))


class FakeClock:
    """Manual clock; sleep() advances it instantly."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeTavily:
    def __init__(self, results_for: Callable[[str], list[RawResult]] | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.fail = False
        self._results_for = results_for or (lambda q: [result(f"https://example.org/{q}")])

    async def search(self, query: str, depth: str, max_results: int):
        self.calls.append((query, depth))
        if self.fail:
            raise RuntimeError("tavily down")
        return self._results_for(query)[:max_results], 1 if depth == "basic" else 2

    async def extract(self, urls: list[str]):
        return {u: f"Full text of {u}" for u in urls}, 1


def paper(n: int, title: str = "A study", citations: int = 10) -> Paper:
    return Paper(
        url=f"https://arxiv.org/abs/2401.000{n:02d}",
        title=f"{title} {n}",
        abstract=f"We find effect number {n} in a sample of {n * 100} students.",
        authors=["Ayesha Khan", "John Q. Smith"],
        year=2024,
        venue="arXiv",
        citations=citations,
        provider="arxiv",
    )


class FakePapers:
    """Paper providers for PaperService: arXiv returns papers, Semantic Scholar none."""

    def __init__(self, papers: list[Paper] | None = None) -> None:
        self.calls: list[str] = []
        self.papers = papers if papers is not None else [paper(1), paper(2), paper(3), paper(4)]

    async def arxiv(self, query: str, limit: int) -> list[Paper]:
        self.calls.append(query)
        return self.papers[:limit]

    async def semantic_scholar(self, query: str, limit: int) -> list[Paper]:
        return []


def result(url: str, title: str = "A page", content: str = "Some useful text.") -> RawResult:
    return RawResult(url=url, title=title, content=content, provider="tavily")


async def make_services(
    settings: Settings,
    client: FakeLLMClient,
    *,
    tavily: FakeTavily | None = None,
    clock: FakeClock | None = None,
    cache: bool = True,
    papers: FakePapers | None = None,
) -> Services:
    engine = make_engine(settings.database_path)
    await init_db(engine)
    sessions = make_session_factory(engine)
    usage = UsageTracker(sessions)
    kwargs = {"clock": clock, "sleep": clock.sleep} if clock else {}
    llm = LLMService(settings, client, usage, LLMResponseCache(sessions, enabled=cache), **kwargs)

    async def no_ddg(query: str, max_results: int) -> list[RawResult]:
        return []

    search = SearchService(
        settings,
        SearchResultCache(sessions, enabled=cache),
        usage,
        tavily=tavily,
        ddg=no_ddg,
    )
    fake_papers = papers or FakePapers()
    paper_service = PaperService(
        SearchResultCache(sessions, enabled=cache),
        arxiv=fake_papers.arxiv,
        semantic_scholar=fake_papers.semantic_scholar,
    )
    return Services(Deps(settings, llm, search, usage, paper_service), engine, sessions)
