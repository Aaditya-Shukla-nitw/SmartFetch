"""Shared domain models for visual semantic image indexing, watching, and search."""

from __future__ import annotations

from dataclasses import dataclass
from PIL import Image
from pydantic import BaseModel, Field


@dataclass
class ImageExtractionResult:
    width: int | None = None
    height: int | None = None
    dhash: int | None = None
    thumbnail: Image.Image | None = None
    skipped_reason: str | None = None


class WatchRoot(BaseModel):
    id: int
    path: str
    recursive: bool = True
    created_at: str


class VirtualFolder(BaseModel):
    id: int
    name: str
    query: str
    top_k: int = 25
    created_at: str


class FileRecord(BaseModel):
    id: int
    root_id: int | None = None
    content_id: int
    path: str
    parent_dir: str
    filename: str
    ext: str
    size_bytes: int
    mtime_ns: int
    volume_id: int | None = None
    file_index: int | None = None
    content_hash: str
    dhash: int | None = None
    width: int | None = None
    height: int | None = None
    status: str = "indexed"
    indexed_at: str


class SearchQuery(BaseModel):
    query: str = Field(..., min_length=1, description="Visual search description")
    limit: int = Field(default=10, ge=1, le=100)
    path_prefix: str | None = None
    modified_after: float | None = Field(
        default=None, description="Unix timestamp (seconds) lower bound"
    )
    modified_before: float | None = Field(
        default=None, description="Unix timestamp (seconds) upper bound"
    )


class SearchResult(BaseModel):
    file_id: int
    path: str
    filename: str
    similarity: float
    size_bytes: int
    mtime_ns: int
    match_kind: str = "visual"


class IndexStatus(BaseModel):
    queued: int = 0
    processed: int = 0
    deduplicated: int = 0
    near_duplicates: int = 0
    skipped: int = 0
    moved: int = 0
    deleted: int = 0
    failed: int = 0
    current_file: str | None = None
    total_indexed_files: int = 0
    total_unique_contents: int = 0
    search_ready: bool = False
    watched_roots: list[WatchRoot] = Field(default_factory=list)
