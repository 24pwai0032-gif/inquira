"""DuckDuckGo fallback search through `ddgs` (no key). Rate limits happen: callers catch."""

import asyncio

from app.tools.types import RawResult


async def ddg_search(query: str, max_results: int) -> list[RawResult]:
    from ddgs import DDGS

    def _run() -> list[dict]:
        return DDGS(timeout=10).text(query, max_results=max_results)

    rows = await asyncio.to_thread(_run)
    return [
        RawResult(
            url=r["href"],
            title=r.get("title") or r["href"],
            content=r.get("body") or "",
            provider="duckduckgo",
        )
        for r in rows
        if r.get("href")
    ]
