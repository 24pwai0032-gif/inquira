"""search(query, depth) -> list[RawResult]: Tavily first, DuckDuckGo as fallback, cached.

Tavily credits are counted in model_usage (model = "tavily"). If Tavily fails once (credits
gone, key problem, outage), it is skipped for the rest of the process.
"""

from collections.abc import Awaitable, Callable

from app.core.config import SEARCH_MAX_RESULTS, Depth, Settings
from app.services.cache import SearchResultCache
from app.services.events import emit
from app.services.usage import TAVILY, UsageTracker
from app.tools.duckduckgo import ddg_search
from app.tools.tavily import TavilyTool
from app.tools.types import RawResult

DdgSearch = Callable[[str, int], Awaitable[list[RawResult]]]


class SearchService:
    def __init__(
        self,
        settings: Settings,
        cache: SearchResultCache,
        usage: UsageTracker,
        *,
        tavily: TavilyTool | None = None,
        ddg: DdgSearch = ddg_search,
    ) -> None:
        self.settings = settings
        self.cache = cache
        self.usage = usage
        self.tavily = tavily
        self.ddg = ddg
        self.tavily_down = tavily is None

    async def search(self, query: str, depth: Depth) -> list[RawResult]:
        if not self.tavily_down and self.tavily is not None:
            tavily_depth = "advanced" if depth == "deep" else "basic"
            key = self.cache.key("tavily", query, tavily_depth)
            if (hit := await self.cache.get(key)) is not None:
                return [RawResult(**r) for r in hit["results"]]
            try:
                results, credits = await self.tavily.search(query, tavily_depth, SEARCH_MAX_RESULTS)
            except Exception as exc:  # any Tavily failure: fall back, don't retry in a loop
                self.tavily_down = True
                emit("warning", message=f"Tavily failed ({type(exc).__name__}), using DuckDuckGo")
            else:
                await self.usage.record(TAVILY, requests=credits)
                await self.cache.set(key, "tavily", {"results": [r.model_dump() for r in results]})
                return results

        if not self.settings.use_duckduckgo_fallback:
            return []
        key = self.cache.key("duckduckgo", query, "basic")
        if (hit := await self.cache.get(key)) is not None:
            return [RawResult(**r) for r in hit["results"]]
        try:
            results = await self.ddg(query, SEARCH_MAX_RESULTS)
        except Exception as exc:
            emit("warning", message=f"DuckDuckGo search failed ({type(exc).__name__})")
            return []
        await self.cache.set(key, "duckduckgo", {"results": [r.model_dump() for r in results]})
        return results

    async def extract(self, urls: list[str]) -> dict[str, str]:
        """Page text for deep runs. Empty when Tavily is unavailable."""
        if self.tavily_down or self.tavily is None or not urls:
            return {}
        try:
            texts, credits = await self.tavily.extract(urls)
        except Exception as exc:
            emit("warning", message=f"Tavily extract failed ({type(exc).__name__})")
            return {}
        await self.usage.record(TAVILY, requests=credits)
        return texts
