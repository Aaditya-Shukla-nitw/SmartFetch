"""Pure visual semantic image search engine."""

from __future__ import annotations

import os
import re

from sfs.core.types import FileRecord, SearchQuery, SearchResult
from sfs.models.base import VisionEmbedder
from sfs.platform.base import PlatformAdapter
from sfs.storage.repositories import FileRepository, SearchRepository


class SearchEngine:
    """Ranks images purely by cosine similarity in the visual-text embedding space."""

    def __init__(
        self,
        *,
        platform: PlatformAdapter,
        file_repo: FileRepository,
        search_repo: SearchRepository,
        vision_embedder: VisionEmbedder,
        candidate_pool: int = 100,
        min_similarity: float = 0.16,
        relative_dropoff: float | None = None,
    ) -> None:
        self.platform = platform
        self.file_repo = file_repo
        self.search_repo = search_repo
        self.vision_embedder = vision_embedder
        self.candidate_pool = candidate_pool
        self.min_similarity = float(min_similarity)
        self.relative_dropoff = (
            None if relative_dropoff is None else float(relative_dropoff)
        )

    def _passes_filters(self, rec: FileRecord, sq: SearchQuery, norm_prefix: str | None) -> bool:
        if rec.status != "indexed":
            return False
        if norm_prefix:
            p_norm = os.path.normcase(rec.path)
            if not (p_norm == norm_prefix or p_norm.startswith(norm_prefix + os.sep)):
                return False
        if sq.modified_after is not None and (rec.mtime_ns / 1e9) < sq.modified_after:
            return False
        if sq.modified_before is not None and (rec.mtime_ns / 1e9) > sq.modified_before:
            return False
        return True

    def search(self, sq: SearchQuery, *, intent: str = "content") -> list[SearchResult]:
        query_text = sq.query.strip()
        if not query_text:
            return []

        q_vec = self.vision_embedder.embed_query_text(query_text)
        pool_k = max(30, sq.limit * 4)
        hits = self.search_repo.knn_vision(
            q_vec, k=pool_k, candidate_pool=self.candidate_pool
        )

        norm_prefix: str | None = None
        if sq.path_prefix:
            norm_prefix = os.path.normcase(
                self.platform.normalize_path(sq.path_prefix).rstrip("\\/")
            )

        ranked_by_file: dict[int, tuple[float, SearchResult]] = {}
        top_sim: float | None = None
        for hit in hits:
            sim = round(1.0 - float(hit["distance"]), 4)
            if sim < self.min_similarity:
                continue
            if (
                self.relative_dropoff is not None
                and top_sim is not None
                and sim < (top_sim - self.relative_dropoff)
            ):
                break
            for rec in self.file_repo.get_files_for_content_id(hit["content_id"]):
                if not self._passes_filters(rec, sq, norm_prefix):
                    continue
                if top_sim is None:
                    top_sim = sim
                filename_score = 0.0
                if intent == "filename":
                    terms = re.findall(r"[A-Za-z0-9_]+", query_text.lower())
                    if terms:
                        filename = rec.filename.lower()
                        filename_score = 0.35 * sum(term in filename for term in terms) / len(terms)
                    if query_text.lower() in rec.filename.lower():
                        filename_score += 0.20
                result = SearchResult(
                        file_id=rec.id,
                        path=rec.path,
                        filename=rec.filename,
                        similarity=sim,
                        size_bytes=rec.size_bytes,
                        mtime_ns=rec.mtime_ns,
                    )
                ranked_by_file[rec.id] = (sim + filename_score, result)

        if intent == "filename":
            terms = re.findall(r"[A-Za-z0-9_]+", query_text.lower())
            for rec in self.file_repo.search_filename(query_text):
                if not self._passes_filters(rec, sq, norm_prefix):
                    continue
                filename = rec.filename.lower()
                matched = sum(term in filename for term in terms)
                if not matched:
                    continue
                coverage = matched / max(1, len(terms))
                filename_score = 1.0 + (0.5 * coverage)
                if query_text.lower() in filename:
                    filename_score += 0.25
                result = SearchResult(
                    file_id=rec.id,
                    path=rec.path,
                    filename=rec.filename,
                    similarity=0.0,
                    size_bytes=rec.size_bytes,
                    mtime_ns=rec.mtime_ns,
                    match_kind="filename",
                )
                previous = ranked_by_file.get(rec.id)
                if previous is None or filename_score > previous[0]:
                    ranked_by_file[rec.id] = (filename_score, result)

        ranked_results = sorted(ranked_by_file.values(), key=lambda item: item[0], reverse=True)
        return [result for _, result in ranked_results[: sq.limit]]
