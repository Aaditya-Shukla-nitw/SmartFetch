"""REST API routes powering search, root management, status, and file inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from sfs.container import SfsContainer
from sfs.core.types import IndexStatus, SearchQuery, SearchResult, WatchRoot

router = APIRouter(prefix="/api", tags=["sfs"])


def _get_container(request: Request) -> SfsContainer:
    return request.app.state.container


class AddRootRequest(BaseModel):
    path: str
    recursive: bool = True
    index_immediately: bool = False


class AddRootResponse(BaseModel):
    root: WatchRoot
    queued_files: int = 0
    sync_summary: dict[str, int] | None = None


class SearchResponse(BaseModel):
    query: str
    count: int
    results: list[SearchResult]


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": "0.1.0"}


@router.get("/status", response_model=IndexStatus)
async def get_status(request: Request) -> IndexStatus:
    container = _get_container(request)
    return container.pipeline.get_status()


@router.get("/roots", response_model=list[WatchRoot])
async def list_roots(request: Request) -> list[WatchRoot]:
    container = _get_container(request)
    return container.root_repo.list_roots()


@router.post("/roots", response_model=AddRootResponse)
async def add_root(payload: AddRootRequest, request: Request) -> AddRootResponse:
    container = _get_container(request)
    canon = container.platform.normalize_path(payload.path)
    p = Path(canon)
    if not p.exists() or not p.is_dir():
        raise HTTPException(status_code=400, detail=f"Directory does not exist: {canon}")

    root = container.root_repo.add_root(canon, recursive=payload.recursive)
    container.monitor.sync_roots()

    if payload.index_immediately:
        summary = container.pipeline.index_directory(canon, recursive=payload.recursive)
        return AddRootResponse(root=root, queued_files=0, sync_summary=summary)

    files = container.pipeline.discover_files(canon, recursive=payload.recursive)
    for fpath in files:
        container.pipeline.enqueue_path(fpath, root_id=root.id)
    return AddRootResponse(root=root, queued_files=len(files))


@router.delete("/roots/{root_id}")
async def delete_root(
    root_id: int,
    request: Request,
    purge_files: bool = Query(default=False),
) -> dict[str, Any]:
    container = _get_container(request)
    removed = container.root_repo.remove_root(root_id, purge_files=purge_files)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Watched root {root_id} not found")
    container.monitor.sync_roots()
    return {"removed": True, "root_id": root_id, "purged_files": purge_files}


@router.post("/reindex")
async def reindex_all(request: Request) -> dict[str, Any]:
    container = _get_container(request)
    summary = container.reconciler.reconcile_all_roots()
    return {"status": "completed", "summary": summary}


@router.post("/search", response_model=SearchResponse)
async def search_files(query: SearchQuery, request: Request) -> SearchResponse:
    container = _get_container(request)
    results = container.search_engine.search(query)
    return SearchResponse(query=query.query, count=len(results), results=results)


@router.get("/files/{file_id}")
async def get_file_details(file_id: int, request: Request) -> dict[str, Any]:
    container = _get_container(request)
    rec = container.file_repo.get_by_id(file_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"File {file_id} not found")
    return {"file": rec}
