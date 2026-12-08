"""Pure visual semantic image search engine."""

from __future__ import annotations

import os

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

    def search(self, sq: SearchQuery) -> list[SearchResult]:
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

        results: list[SearchResult] = []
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
                results.append(
                    SearchResult(
                        file_id=rec.id,
                        path=rec.path,
                        filename=rec.filename,
                        similarity=sim,
                        size_bytes=rec.size_bytes,
                        mtime_ns=rec.mtime_ns,
                    )
                )
                if len(results) >= sq.limit:
                    return results

        return results
