"""FastAPI application factory with background watcher and worker lifecycle."""

from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sfs.api.routes import router
from sfs.config import Settings
from sfs.container import SfsContainer


def create_app(
    container: SfsContainer | None = None,
    *,
    settings: Settings | None = None,
    start_watcher: bool = True,
    reconcile_on_start: bool = True,
) -> FastAPI:
    owns_container = container is None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active_container = container or SfsContainer(settings=settings)
        app.state.container = active_container
        active_container.pipeline.start_worker()
        if reconcile_on_start:
            active_container.reconciler.reconcile_all_roots()
        if start_watcher:
            active_container.monitor.start()
        try:
            yield
        finally:
            if owns_container:
                active_container.close()

    app = FastAPI(
        title="NextGenFileSystem API",
        version="0.1.0",
        description="Privacy-first local Semantic File System backend (Images + PDFs)",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app
