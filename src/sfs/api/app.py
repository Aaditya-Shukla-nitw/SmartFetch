"""FastAPI application factory serving both the REST API and the Desktop GUI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
import threading
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sfs.api.routes import router
from sfs.config import Settings
from sfs.container import SfsContainer

_UI_DIR = Path(__file__).resolve().parent.parent / "ui"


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
        if start_watcher:
            active_container.monitor.start()
        if reconcile_on_start:
            # Run offline reconciliation in the background so the server binds port 8765 immediately
            def _startup_reconcile() -> None:
                active_container.reconciler.reconcile_all_roots()
                active_container.doc_pipeline.reconcile_all_roots()

            threading.Thread(
                target=_startup_reconcile,
                name="sfs-startup-reconcile",
                daemon=True,
            ).start()
        # Preload the lightweight search text model in the background so first search is instant
        preload_fn = getattr(active_container.vision_embedder, "preload_search_model", None)
        if callable(preload_fn):
            threading.Thread(
                target=preload_fn,
                name="sfs-preload-search",
                daemon=True,
            ).start()
        try:
            yield
        finally:
            if owns_container:
                active_container.close()

    app = FastAPI(
        title="NextGenFileSystem API",
        version="0.1.0",
        description="Local privacy-first Visual Semantic Image Search & Desktop GUI",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _no_cache_ui(request, call_next):
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    app.include_router(router)

    if _UI_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(_UI_DIR)), name="ui-static")

        @app.get("/", include_in_schema=False)
        async def serve_gui_index() -> FileResponse:
            return FileResponse(
                str(_UI_DIR / "index.html"),
                headers={"Cache-Control": "no-store, max-age=0"},
            )

    return app
