"""REST API routes powering search, thumbnails, previews, folder picker, and root management."""

from __future__ import annotations

import io
import os
import subprocess
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from PIL import Image, ImageOps
from pydantic import BaseModel

from sfs.container import SfsContainer
from sfs.core.types import IndexStatus, SearchQuery, SearchResult, VirtualFolder, WatchRoot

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


class CreateVirtualFolderRequest(BaseModel):
    name: str
    query: str
    top_k: int = 25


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


@router.get("/files/{file_id}/thumbnail")
async def get_file_thumbnail(
    file_id: int,
    request: Request,
    size: int = Query(default=240, ge=48, le=1024),
) -> Response:
    """Return a fast, EXIF-oriented JPEG thumbnail for list & preview cards."""
    container = _get_container(request)
    rec = container.file_repo.get_by_id(file_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"File {file_id} not found")
    p = Path(rec.path)
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Image file missing on disk")

    try:
        with Image.open(p) as raw:
            if raw.format == "JPEG" and max(raw.size) > size * 2:
                raw.draft("RGB", (size * 2, size * 2))
            img = ImageOps.exif_transpose(raw).convert("RGB")
            img.thumbnail((size, size), Image.Resampling.BILINEAR)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=84, optimize=True)
            return Response(
                content=buf.getvalue(),
                media_type="image/jpeg",
                headers={"Cache-Control": "public, max-age=3600"},
            )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not render thumbnail: {exc}") from exc


@router.get("/files/{file_id}/image")
async def get_full_image(file_id: int, request: Request) -> FileResponse:
    """Serve the full-resolution image for the main preview pane."""
    container = _get_container(request)
    rec = container.file_repo.get_by_id(file_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"File {file_id} not found")
    p = Path(rec.path)
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Image file missing on disk")
    return FileResponse(str(p), headers={"Cache-Control": "public, max-age=3600"})


@router.post("/files/{file_id}/open")
async def open_file_in_os(file_id: int, request: Request) -> dict[str, Any]:
    """Open the image in the system default photo viewer."""
    container = _get_container(request)
    rec = container.file_repo.get_by_id(file_id)
    if rec is None or not Path(rec.path).is_file():
        raise HTTPException(status_code=404, detail="Image file not found")
    if os.name == "nt":
        os.startfile(rec.path)
    return {"opened": True, "path": rec.path}


@router.post("/files/{file_id}/reveal")
async def reveal_file_in_explorer(file_id: int, request: Request) -> dict[str, Any]:
    """Open Windows File Explorer with the image highlighted."""
    container = _get_container(request)
    rec = container.file_repo.get_by_id(file_id)
    if rec is None or not Path(rec.path).is_file():
        raise HTTPException(status_code=404, detail="Image file not found")
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", rec.path])
    return {"revealed": True, "path": rec.path}


def _pick_folder_native() -> str | None:
    """Open a native Windows folder picker in a dedicated subprocess (avoids Tcl thread crash)."""
    import sys

    script = (
        "import tkinter as tk; from tkinter import filedialog; "
        "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True); "
        "p = filedialog.askdirectory(title='Select Folder to Index'); "
        "r.destroy(); print(p or '', end='')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "Folder dialog exited with error")
    chosen = proc.stdout.strip()
    return chosen if chosen else None


@router.post("/dialog/pick-folder")
async def pick_folder_dialog() -> dict[str, str | None]:
    """Launch a native Windows folder selection dialog for the GUI."""
    import anyio

    try:
        chosen = await anyio.to_thread.run_sync(_pick_folder_native)
        return {"path": chosen}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Folder picker unavailable: {exc}") from exc


# --- Virtual Semantic Folders (Collections & WinFsp Drive) ---

@router.get("/vfolders", response_model=list[VirtualFolder])
async def list_virtual_folders(request: Request) -> list[VirtualFolder]:
    container = _get_container(request)
    return container.vfolder_repo.list_folders()


@router.post("/vfolders", response_model=VirtualFolder)
async def create_virtual_folder(
    payload: CreateVirtualFolderRequest, request: Request
) -> VirtualFolder:
    container = _get_container(request)
    try:
        return container.vfolder_repo.upsert_folder(
            name=payload.name, query=payload.query, top_k=payload.top_k
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/vfolders/{folder_id}")
async def delete_virtual_folder(folder_id: int, request: Request) -> dict[str, Any]:
    container = _get_container(request)
    removed = container.vfolder_repo.delete_folder(folder_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Virtual folder {folder_id} not found")
    return {"removed": True, "folder_id": folder_id}


class MountDriveRequest(BaseModel):
    drive: str = "S:"
    open_explorer: bool = True


@router.get("/drive/status")
async def drive_status(request: Request) -> dict[str, Any]:
    return _get_container(request).drive_manager.status()


@router.post("/drive/mount")
async def mount_drive(payload: MountDriveRequest, request: Request) -> dict[str, Any]:
    try:
        return _get_container(request).drive_manager.mount(
            drive=payload.drive, open_explorer=payload.open_explorer
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/drive/unmount")
async def unmount_drive(request: Request) -> dict[str, Any]:
    return _get_container(request).drive_manager.unmount()
