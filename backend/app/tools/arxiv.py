"""arXiv paper search through the `arxiv` package (free, no key).

The package is synchronous (requests), so calls run in a thread. arXiv asks for one request every
few seconds: one shared client keeps a 3 second gap, and a lock stops parallel calls.
"""

import asyncio
import re
from typing import Any

from app.tools.types import Paper

ARXIV_DELAY_S = 3.0
_lock = asyncio.Lock()
_client: Any = None


def _get_client(page_size: int) -> Any:
    global _client
    if _client is None:
        import arxiv

        _client = arxiv.Client(page_size=page_size, delay_seconds=ARXIV_DELAY_S, num_retries=1)
    return _client


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "by",
    "do",
    "does",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "vs",
    "what",
    "when",
    "which",
    "who",
    "why",
    "with",
}
MAX_TERMS = 4


def _clean(text: str) -> str:
    return " ".join(text.split())


def build_query(text: str) -> str:
    """'health effects of microplastics' -> 'all:health AND all:effects AND all:microplastics'.

    A plain multi-word query matches any word, which brings back unrelated papers.
    """
    words = [w for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9-]+", text.lower()) if w not in STOPWORDS]
    terms = list(dict.fromkeys(words))[:MAX_TERMS]
    return " AND ".join(f"all:{t}" for t in terms) or text


async def arxiv_search(query: str, max_results: int) -> list[Paper]:
    import arxiv

    def _run() -> list[Any]:
        search = arxiv.Search(query=build_query(query), max_results=max_results)
        return list(_get_client(max_results).results(search))

    async with _lock:
        rows = await asyncio.to_thread(_run)
    return [
        Paper(
            url=r.entry_id.replace("http://", "https://"),
            title=_clean(r.title),
            abstract=_clean(r.summary),
            authors=[a.name for a in r.authors],
            year=r.published.year if r.published else None,
            venue=_clean(r.journal_ref) if r.journal_ref else "arXiv",
            provider="arxiv",
        )
        for r in rows
        if r.summary
    ]
