"""Tavily search and extract (free plan: basic search = 1 credit, advanced = 2)."""

from typing import Any, Literal

from app.tools.types import RawResult

TavilyDepth = Literal["basic", "advanced"]
CREDITS = {"basic": 1, "advanced": 2}


class TavilyTool:
    def __init__(self, api_key: str, client: Any | None = None) -> None:
        if client is None:
            from tavily import AsyncTavilyClient

            client = AsyncTavilyClient(api_key=api_key)
        self._client = client

    async def search(
        self, query: str, depth: TavilyDepth, max_results: int
    ) -> tuple[list[RawResult], int]:
        """Return results and the credits spent."""
        response = await self._client.search(
            query, search_depth=depth, max_results=max_results, include_usage=True
        )
        results = [
            RawResult(
                url=r["url"],
                title=r.get("title") or r["url"],
                content=r.get("content") or "",
                score=r.get("score"),
                provider="tavily",
            )
            for r in response.get("results", [])
            if r.get("url")
        ]
        credits = (response.get("usage") or {}).get("credits", CREDITS[depth])
        return results, int(credits)

    async def extract(self, urls: list[str]) -> tuple[dict[str, str], int]:
        """Return page text by URL and the credits spent (basic: 1 credit per 5 URLs)."""
        response = await self._client.extract(urls, extract_depth="basic", include_usage=True)
        texts = {r["url"]: r.get("raw_content") or "" for r in response.get("results", [])}
        credits = (response.get("usage") or {}).get("credits", max(1, -(-len(urls) // 5)))
        return texts, int(credits)
