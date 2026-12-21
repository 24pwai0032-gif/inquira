"""Response caches in SQLite: LLM responses (llm_cache) and search results (search_cache).

LLM key = SHA-256 of model + full prompt + schema name (docs/05-free-tier-groq.md, rule 6).
"""

import hashlib
import json

from app.db.models import LLMCache, SearchCache
from app.db.session import SessionFactory


def cache_key(*parts: str) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8"))
        h.update(b"\x1f")  # separator, so ("ab", "c") and ("a", "bc") differ
    return h.hexdigest()


class LLMResponseCache:
    def __init__(self, sessions: SessionFactory, *, enabled: bool) -> None:
        self._sessions = sessions
        self.enabled = enabled

    @staticmethod
    def key(model: str, messages: list[dict[str, str]], schema_name: str) -> str:
        return cache_key(model, json.dumps(messages, ensure_ascii=False), schema_name)

    async def get(self, key: str) -> dict | None:
        if not self.enabled:
            return None
        async with self._sessions() as session:
            row = await session.get(LLMCache, key)
        return row.response if row else None

    async def set(self, key: str, model: str, response: dict) -> None:
        if not self.enabled:
            return
        async with self._sessions() as session:
            await session.merge(LLMCache(key=key, model=model, response=response))
            await session.commit()


class SearchResultCache:
    def __init__(self, sessions: SessionFactory, *, enabled: bool) -> None:
        self._sessions = sessions
        self.enabled = enabled

    @staticmethod
    def key(provider: str, query: str, depth: str) -> str:
        return cache_key(provider, query.strip().lower(), depth)

    async def get(self, key: str) -> dict | None:
        if not self.enabled:
            return None
        async with self._sessions() as session:
            row = await session.get(SearchCache, key)
        return row.response if row else None

    async def set(self, key: str, provider: str, response: dict) -> None:
        if not self.enabled:
            return
        async with self._sessions() as session:
            await session.merge(SearchCache(key=key, provider=provider, response=response))
            await session.commit()
