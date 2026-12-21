"""Build the shared services once per process; nodes get them through the run config."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.db.session import SessionFactory, init_db, make_engine, make_session_factory
from app.services.cache import LLMResponseCache, SearchResultCache
from app.services.llm import GroqClient, LLMClient, LLMService
from app.services.usage import UsageTracker
from app.tools.search import SearchService
from app.tools.tavily import TavilyTool


@dataclass
class Deps:
    """What agents need at run time. Passed as config["configurable"]["deps"]."""

    settings: Settings
    llm: LLMService
    search: SearchService
    usage: UsageTracker


@dataclass
class Services:
    deps: Deps
    engine: AsyncEngine
    sessions: SessionFactory

    async def close(self) -> None:
        await self.engine.dispose()


async def create_services(
    settings: Settings,
    *,
    llm_client: LLMClient | None = None,
    search: SearchService | None = None,
    cache_enabled: bool | None = None,
) -> Services:
    engine = make_engine(settings.database_path)
    await init_db(engine)
    sessions = make_session_factory(engine)
    use_cache = settings.cache_llm_responses if cache_enabled is None else cache_enabled

    usage = UsageTracker(sessions)
    client = llm_client or GroqClient(settings.groq_api_key.get_secret_value())
    llm = LLMService(settings, client, usage, LLMResponseCache(sessions, enabled=use_cache))
    if search is None:
        tavily = (
            TavilyTool(settings.tavily_api_key.get_secret_value())
            if settings.has_tavily_key
            else None
        )
        search = SearchService(
            settings, SearchResultCache(sessions, enabled=use_cache), usage, tavily=tavily
        )
    return Services(Deps(settings, llm, search, usage), engine, sessions)
