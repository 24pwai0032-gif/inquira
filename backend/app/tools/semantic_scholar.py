"""Semantic Scholar paper search (free; an API key only raises the limits).

Unauthenticated requests share a public pool and often get 429: wait briefly and retry once,
then give up quietly (the Paper Researcher can work with arXiv alone).
"""

import asyncio
from collections.abc import Awaitable, Callable

import httpx

from app.tools.types import Paper

S2_SEARCH_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
S2_FIELDS = "title,abstract,authors,year,citationCount,url,venue"
S2_RETRY_WAIT_S = 2.0


async def s2_search(
    query: str,
    max_results: int,
    *,
    api_key: str = "",
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> list[Paper]:
    headers = {"x-api-key": api_key} if api_key else {}
    params: dict[str, str | int] = {"query": query, "limit": max_results, "fields": S2_FIELDS}
    async with httpx.AsyncClient(timeout=15.0, headers=headers) as http:
        resp = await http.get(S2_SEARCH_URL, params=params)
        if resp.status_code == 429:
            await sleep(S2_RETRY_WAIT_S)
            resp = await http.get(S2_SEARCH_URL, params=params)
        resp.raise_for_status()
    papers = []
    for p in resp.json().get("data") or []:
        if not p.get("abstract") or not p.get("url"):
            continue
        papers.append(
            Paper(
                url=p["url"],
                title=" ".join(str(p.get("title") or p["url"]).split()),
                abstract=" ".join(p["abstract"].split()),
                authors=[a["name"] for a in p.get("authors") or [] if a.get("name")],
                year=p.get("year"),
                venue=p.get("venue") or None,
                citations=p.get("citationCount"),
                provider="semantic_scholar",
            )
        )
    return papers
