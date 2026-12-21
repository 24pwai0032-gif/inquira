"""papers.search(query) -> list[Paper]: arXiv and Semantic Scholar together, each cached.

A provider that fails is skipped for COOLDOWN_S with one warning (the public Semantic Scholar
pool often answers 429); the other one still answers.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

from app.services.cache import SearchResultCache
from app.services.events import emit
from app.tools.arxiv import arxiv_search
from app.tools.semantic_scholar import s2_search
from app.tools.types import Paper

PaperSearch = Callable[[str, int], Awaitable[list[Paper]]]
PAPERS_PER_QUERY = 5
COOLDOWN_S = 600.0  # after a failure, skip the provider for 10 minutes


class PaperService:
    def __init__(
        self,
        cache: SearchResultCache,
        *,
        arxiv: PaperSearch = arxiv_search,
        semantic_scholar: PaperSearch = s2_search,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.cache = cache
        self.clock = clock
        self.down_until: dict[str, float] = {}
        self.providers: dict[str, PaperSearch] = {
            "arxiv": arxiv,
            "semantic_scholar": semantic_scholar,
        }

    async def search(self, query: str, limit: int = PAPERS_PER_QUERY) -> list[Paper]:
        batches = await asyncio.gather(
            *(self._one(name, fn, query, limit) for name, fn in self.providers.items())
        )
        return [p for batch in batches for p in batch]

    async def _one(self, name: str, fn: PaperSearch, query: str, limit: int) -> list[Paper]:
        key = self.cache.key(name, query, str(limit))
        if (hit := await self.cache.get(key)) is not None:
            return [Paper(**p) for p in hit["papers"]]
        if self.down_until.get(name, 0) > self.clock():
            return []
        try:
            papers = await fn(query, limit)
        except Exception as exc:  # network, 429 after retry, parse error: skip this provider
            if self.down_until.get(name, 0) > self.clock():
                return []  # a parallel search already failed and warned
            self.down_until[name] = self.clock() + COOLDOWN_S
            emit(
                "warning",
                message=f"{name} search failed ({type(exc).__name__}); "
                f"skipping it for {int(COOLDOWN_S // 60)} min",
            )
            return []
        await self.cache.set(key, name, {"papers": [p.model_dump() for p in papers]})
        return papers
