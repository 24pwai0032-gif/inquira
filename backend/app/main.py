"""FastAPI app: CORS, routers, and the lifespan that builds the shared services.

On startup: database tables, the SQLite checkpointer (kept open while the app runs), the run
manager, and any run a previous server left half-way is marked failed. Paused runs survive a
restart: their state is in the checkpoint file.
"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import health, reports, runs, stream, usage
from app.core.config import Settings, get_settings
from app.db.seed import seed_from_file
from app.db.store import RunStore
from app.graph.builder import sqlite_checkpointer
from app.graph.runner import RunManager
from app.services.container import Services, create_services

API_PREFIX = "/api"
log = logging.getLogger("inquira")

ServicesFactory = Callable[[Settings], Awaitable[Services]]


def create_app(
    settings: Settings | None = None, *, services_factory: ServicesFactory | None = None
) -> FastAPI:
    settings = settings or get_settings()
    make_services = services_factory or create_services

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        services = await make_services(settings)
        store = RunStore(services.sessions)
        if failed := await store.fail_orphans():
            log.warning("Marked %d unfinished runs as failed after a restart", failed)
        if settings.seed_demo_runs:
            path = settings.resolve_path(settings.demo_runs_file)
            if added := await seed_from_file(services.sessions, path):
                log.info("Loaded %d recorded demo runs from %s", added, path.name)
        async with sqlite_checkpointer(settings.resolve_path(settings.checkpoint_db)) as saver:
            app.state.settings = settings
            app.state.store = store
            app.state.runs = RunManager(services.deps, store, saver, settings)
            try:
                yield
            finally:
                await app.state.runs.shutdown()
        await services.close()

    app = FastAPI(
        title="Inquira API",
        version=__version__,
        description="Multi-agent research report generator. Ask one question, get a cited report.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )
    for module in (health, runs, stream, reports, usage):
        app.include_router(module.router, prefix=API_PREFIX)
    return app


app = create_app()
