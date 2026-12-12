"""Domain models for the separate Documents & OCR subsystem."""

from __future__ import annotations

from dataclasses import dataclass
from pydantic import BaseModel, Field


@dataclass
class ExtractedPage:
    page_num: int
    text: str
    used_ocr: bool = False


@dataclass
class ExtractedDocument:
    doc_type: str  # "pdf", "docx", "text", "image_ocr"
    pages: list[ExtractedPage]

    @property
    def page_count(self) -> int:
        return max(1, len(self.pages))

    @property
    def ocr_pages(self) -> int:
        return sum(1 for p in self.pages if p.used_ocr)

    @property
    def full_text(self) -> str:
        parts = []
        for p in self.pages:
            t = p.text.strip()
            if t:
                parts.append(f"--- Page {p.page_num} ---\n{t}" if len(self.pages) > 1 else t)
        return "\n\n".join(parts)


@dataclass
class TextChunk:
    page_num: int
    chunk_index: int
    text: str
    embed_text: str  # Includes [Document: ... | Page N] header for richer context


class DocRoot(BaseModel):
    id: int
    path: str
    recursive: bool = True
    created_at: str


class DocSearchResult(BaseModel):
    file_id: int
    path: str
    filename: str
    doc_type: str
    page_num: int
    page_count: int
    ocr_pages: int
    score: float
    match_kind: str  # "filename", "hybrid", "keyword", "semantic"
    snippet: str
    size_bytes: int
    mtime_ns: int


class DocDetail(BaseModel):
    file_id: int
    path: str
    filename: str
    doc_type: str
    page_count: int
    ocr_pages: int
    char_count: int
    size_bytes: int
    mtime_ns: int
    full_text: str


class DocStatus(BaseModel):
    indexing: bool = False
    current_file: str | None = None
    processed: int = 0
    total_to_index: int = 0
    total_docs: int = 0
    total_chunks: int = 0
    embedder_ready: bool = False
    ocr_available: bool = False
    doc_roots: list[DocRoot] = Field(default_factory=list)
