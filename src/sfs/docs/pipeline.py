"""Separate document & OCR indexing pipeline (never mixes with visual photo search)."""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Callable

from sfs.config import Settings
from sfs.docs.chunker import chunk_document
from sfs.docs.embedder import TextEmbedder
from sfs.docs.extractors import OcrBackend, extract_document
from sfs.docs.repository import DocRepository, DocRootRepository
from sfs.docs.types import DocStatus
from sfs.platform.base import PlatformAdapter

DocProgressCallback = Callable[[int, int, Path, str], None]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


class DocIndexingPipeline:
    """Indexes PDFs, DOCX, text files, and scanned document images into isolated doc_* tables."""

    def __init__(
        self,
        *,
        settings: Settings,
        platform: PlatformAdapter,
        doc_root_repo: DocRootRepository,
        doc_repo: DocRepository,
        ocr_backend: OcrBackend,
        text_embedder: TextEmbedder,
    ) -> None:
        self.settings = settings
        self.platform = platform
        self.doc_root_repo = doc_root_repo
        self.doc_repo = doc_repo
        self.ocr_backend = ocr_backend
        self.text_embedder = text_embedder
        self._lock = threading.Lock()
        self._indexing = False
        self._current_file: str | None = None
        self._processed = 0
        self._total_to_index = 0

    @property
    def all_supported_exts(self) -> set[str]:
        return self.settings.supported_doc_exts | self.settings.supported_ocr_image_exts

    def is_supported_file(self, path: Path) -> bool:
        return path.suffix.lower() in self.all_supported_exts

    def _discover_files(self, root_dir: Path, recursive: bool = True) -> list[Path]:
        excluded = self.settings.excluded_dir_names
        discovered: list[Path] = []
        if not recursive:
            for item in root_dir.iterdir():
                if item.is_file() and self.is_supported_file(item):
                    discovered.append(item)
            return sorted(discovered)

        for cur_root, dirnames, filenames in os.walk(root_dir):
            dirnames[:] = [
                d for d in dirnames if d.lower() not in excluded and not d.startswith(".")
            ]
            base = Path(cur_root)
            for fname in filenames:
                p = base / fname
                if self.is_supported_file(p):
                    discovered.append(p)
        return sorted(discovered)

    def index_directory(
        self,
        folder: str | Path,
        *,
        recursive: bool = True,
        force: bool = False,
        on_progress: DocProgressCallback | None = None,
    ) -> dict[str, int]:
        canon_root = self.platform.normalize_path(folder)
        root_rec = self.doc_root_repo.add_root(canon_root, recursive=recursive)
        files = self._discover_files(Path(canon_root), recursive=recursive)

        summary = {
            "total": len(files),
            "indexed": 0,
            "deduplicated": 0,
            "skipped": 0,
            "empty": 0,
            "failed": 0,
        }

        with self._lock:
            self._indexing = True
            self._processed = 0
            self._total_to_index = len(files)
            self._current_file = None

        try:
            for idx, fpath in enumerate(files, start=1):
                self._current_file = fpath.name
                outcome = "skipped"
                try:
                    outcome = self._index_one(fpath, root_id=root_rec.id, force=force)
                    summary[outcome] = summary.get(outcome, 0) + 1
                except Exception:
                    outcome = "failed"
                    summary["failed"] += 1
                finally:
                    self._processed = idx
                    if on_progress:
                        on_progress(idx, len(files), fpath, outcome)
        finally:
            self._indexing = False
            self._current_file = None
            self._total_to_index = 0
            if self.settings.low_memory_mode:
                self.text_embedder.unload()

        return summary

    def _index_one(self, fpath: Path, *, root_id: int | None, force: bool) -> str:
        canon = self.platform.normalize_path(fpath)
        fid = self.platform.get_file_identity(fpath)
        if fid is None or fid.size_bytes == 0:
            return "skipped"

        existing = self.doc_repo.get_file_by_path(canon)
        if (
            not force
            and existing is not None
            and existing["mtime_ns"] == fid.mtime_ns
            and existing["size_bytes"] == fid.size_bytes
        ):
            return "skipped"

        content_hash = _sha256_file(fpath)
        existing_cid = self.doc_repo.get_content_by_hash(content_hash)
        if existing_cid is not None:
            self.doc_repo.upsert_file(
                root_id=root_id,
                content_id=existing_cid,
                path=canon,
                parent_dir=str(Path(canon).parent),
                filename=fpath.name,
                ext=fpath.suffix.lower(),
                size_bytes=fid.size_bytes,
                mtime_ns=fid.mtime_ns,
                volume_id=fid.volume_id,
                file_index=fid.file_index,
            )
            return "deduplicated"

        extracted = extract_document(
            fpath,
            ocr_backend=self.ocr_backend,
            pdf_ocr_min_chars=self.settings.doc_pdf_ocr_min_chars,
        )
        chunks = chunk_document(
            extracted,
            filename=fpath.name,
            max_words=self.settings.doc_chunk_words,
            overlap_words=self.settings.doc_chunk_overlap,
        )
        if not chunks:
            return "empty"

        embeddings = self.text_embedder.embed_documents([c.embed_text for c in chunks])
        content_id = self.doc_repo.insert_content_and_chunks(
            content_hash=content_hash,
            doc_type=extracted.doc_type,
            page_count=extracted.page_count,
            ocr_pages=extracted.ocr_pages,
            full_text=extracted.full_text,
            filename=fpath.name,
            chunks=chunks,
            embeddings=embeddings,
        )
        self.doc_repo.upsert_file(
            root_id=root_id,
            content_id=content_id,
            path=canon,
            parent_dir=str(Path(canon).parent),
            filename=fpath.name,
            ext=fpath.suffix.lower(),
            size_bytes=fid.size_bytes,
            mtime_ns=fid.mtime_ns,
            volume_id=fid.volume_id,
            file_index=fid.file_index,
        )
        return "indexed"

    def get_status(self) -> DocStatus:
        return DocStatus(
            indexing=self._indexing,
            current_file=self._current_file,
            processed=self._processed,
            total_to_index=self._total_to_index,
            total_docs=self.doc_repo.count_files(),
            total_chunks=self.doc_repo.count_chunks(),
            embedder_ready=self.text_embedder.is_ready,
            ocr_available=self.ocr_backend.is_available,
            doc_roots=self.doc_root_repo.list_roots(),
        )
