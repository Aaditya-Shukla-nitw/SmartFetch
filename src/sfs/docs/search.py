"""Two-lane Hybrid Document Search: SQLite FTS5 (exact IDs/words) + 1-bit Binary/f16 Vectors (meaning)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sfs.docs.embedder import TextEmbedder
from sfs.docs.repository import DocRepository, extract_query_terms
from sfs.docs.types import DocSearchResult

_RRF_K = 60.0


def _build_snippet(text: str, query: str, max_len: int = 240) -> str:
    """Return a readable excerpt centered around the first matching query term."""
    clean = " ".join(text.split())
    if len(clean) <= max_len:
        return clean

    terms = [t for t in re.findall(r"[A-Za-z0-9_]+", query.lower()) if len(t) >= 2]
    lower = clean.lower()
    hit_pos = -1
    for t in terms:
        pos = lower.find(t)
        if pos != -1:
            hit_pos = pos
            break

    if hit_pos == -1:
        return clean[:max_len].rstrip() + "..."

    start = max(0, hit_pos - 70)
    end = min(len(clean), start + max_len)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    return prefix + clean[start:end].strip() + suffix


class DocSearchEngine:
    """Combines FTS5 keyword hits and semantic vector hits using Reciprocal Rank Fusion (RRF)."""

    def __init__(
        self,
        *,
        doc_repo: DocRepository,
        text_embedder: TextEmbedder,
        candidate_pool: int = 100,
        min_semantic_similarity: float = 0.56,
    ) -> None:
        self.doc_repo = doc_repo
        self.text_embedder = text_embedder
        self.candidate_pool = candidate_pool
        self.min_semantic_similarity = float(min_semantic_similarity)

    def search(
        self,
        query: str,
        *,
        limit: int = 15,
        doc_type: str | None = None,
        exclude_doc_types: set[str] | None = None,
        path_prefix: str | None = None,
        intent: str = "content",
    ) -> list[DocSearchResult]:
        q = query.strip()
        if not q:
            return []

        # Lane 1: Exact & stemmed keyword matches (great for IDs, codes, names, numbers)
        fts_hits = self.doc_repo.search_fts(q, limit=50)

        # Lane 2: Semantic meaning matches (1-bit binary filter -> exact float16 cosine)
        q_vec = self.text_embedder.embed_query(q)
        vec_hits = self.doc_repo.search_vector(
            q_vec, limit=50, candidate_pool=self.candidate_pool
        )

        # Combine chunk scores via Reciprocal Rank Fusion (RRF)
        chunk_scores: dict[int, dict[str, Any]] = {}
        for rank, row in enumerate(fts_hits, start=1):
            cid = int(row["chunk_id"])
            entry = chunk_scores.setdefault(
                cid,
                {
                    "content_id": int(row["content_id"]),
                    "page_num": int(row["page_num"]),
                    "text": row["text"],
                    "rrf": 0.0,
                    "has_fts": False,
                    "has_vec": False,
                    "vec_sim": 0.0,
                },
            )
            entry["rrf"] += 1.0 / (_RRF_K + rank)
            entry["has_fts"] = True

        for rank, row in enumerate(vec_hits, start=1):
            cid = int(row["chunk_id"])
            sim = float(row.get("similarity", 0.0))
            # Filter out weak semantic-only hits (unrelated docs/posters) while always keeping FTS keyword matches
            if cid not in chunk_scores and sim < self.min_semantic_similarity:
                continue
            entry = chunk_scores.setdefault(
                cid,
                {
                    "content_id": int(row["content_id"]),
                    "page_num": int(row["page_num"]),
                    "text": row["text"],
                    "rrf": 0.0,
                    "has_fts": False,
                    "has_vec": False,
                    "vec_sim": 0.0,
                },
            )
            entry["rrf"] += 1.0 / (_RRF_K + rank)
            entry["has_vec"] = True
            entry["vec_sim"] = max(float(entry["vec_sim"]), sim)

        # Exact-code boost when an alphanumeric token with digits appears verbatim
        code_tokens = [
            t.lower()
            for t in re.findall(r"[A-Za-z0-9_-]{4,}", q)
            if any(ch.isdigit() for ch in t)
        ]
        # Multi-term coverage boost using meaningful content words (not stop words)
        query_words = [w.lower() for w in extract_query_terms(q)]
        filtered_scores: dict[int, dict[str, Any]] = {}
        for cid, entry in chunk_scores.items():
            lower_txt = entry["text"].lower()
            has_code_hit = bool(code_tokens and any(tok in lower_txt for tok in code_tokens))
            if has_code_hit:
                entry["rrf"] += 0.025
            matched = sum(1 for w in query_words if w in lower_txt) if query_words else 0
            if len(query_words) >= 3:
                has_strong_vec = float(entry["vec_sim"]) >= self.min_semantic_similarity
                if not has_strong_vec and not has_code_hit and matched < 2:
                    continue
            if len(query_words) >= 2 and matched > 0:
                entry["rrf"] += 0.015 * (matched / len(query_words))
            filtered_scores[cid] = entry

        # Group by document (content_id), keeping the single best-scoring chunk/page per doc
        best_by_content: dict[int, dict[str, Any]] = {}
        for entry in filtered_scores.values():
            content_id = entry["content_id"]
            prev = best_by_content.get(content_id)
            if prev is None or entry["rrf"] > prev["rrf"]:
                best_by_content[content_id] = entry

        files_map = self.doc_repo.get_files_for_contents(list(best_by_content.keys()))
        norm_type = doc_type.strip().lower() if doc_type else None
        norm_excluded = {t.strip().lower() for t in exclude_doc_types} if exclude_doc_types else set()
        norm_prefix = path_prefix.strip().lower() if path_prefix else None

        scored_results: list[DocSearchResult] = []
        filename_results: list[DocSearchResult] = []
        for content_id, entry in best_by_content.items():
            files = files_map.get(content_id, [])
            if not files:
                continue

            if entry["has_fts"] and entry["has_vec"]:
                match_kind = "hybrid"
            elif entry["has_fts"]:
                match_kind = "keyword"
            else:
                match_kind = "semantic"

            snippet = _build_snippet(entry["text"], q)
            for f in files:
                f_type = f["doc_type"].lower()
                if norm_type and f_type != norm_type:
                    continue
                if norm_excluded and f_type in norm_excluded:
                    continue
                if norm_prefix and not f["path"].lower().startswith(norm_prefix):
                    continue
                if not Path(f["path"]).is_file():
                    continue

                score = float(entry["rrf"])
                # Both intents retain filename evidence, with a stronger weight for Filename.
                if query_words:
                    fname_lower = f["filename"].lower()
                    fname_hits = sum(1 for w in query_words if w in fname_lower)
                    if intent == "filename" and fname_hits:
                        score += 0.18 * (fname_hits / len(query_words))
                    elif intent == "content" and fname_hits:
                        score += 0.03 * (fname_hits / len(query_words))
                    if q.lower() in fname_lower:
                        score += 0.12 if intent == "filename" else 0.02

                scored_results.append(
                    DocSearchResult(
                        file_id=int(f["file_id"]),
                        path=f["path"],
                        filename=f["filename"],
                        doc_type=f["doc_type"],
                        page_num=entry["page_num"],
                        page_count=int(f["page_count"]),
                        ocr_pages=int(f["ocr_pages"]),
                        score=round(score, 5),
                        match_kind=match_kind,
                        snippet=snippet,
                        size_bytes=int(f["size_bytes"]),
                        mtime_ns=int(f["mtime_ns"]),
                    )
                )

        if intent == "filename" and query_words:
            # Search file basenames directly so matches do not depend on OCR/text
            # extraction or on appearing in the semantic candidate pool.
            for f in self.doc_repo.search_filename(q):
                f_type = f["doc_type"].lower()
                if norm_type and f_type != norm_type:
                    continue
                if norm_excluded and f_type in norm_excluded:
                    continue
                if norm_prefix and not f["path"].lower().startswith(norm_prefix):
                    continue
                if not Path(f["path"]).is_file():
                    continue

                fname_lower = f["filename"].lower()
                matched = sum(term in fname_lower for term in query_words)
                if not matched:
                    continue
                coverage = matched / len(query_words)
                score = 0.45 + 0.35 * coverage
                if q.lower() in fname_lower:
                    score += 0.20
                filename_results.append(
                    DocSearchResult(
                        file_id=int(f["file_id"]),
                        path=f["path"],
                        filename=f["filename"],
                        doc_type=f["doc_type"],
                        page_num=0,
                        page_count=int(f["page_count"]),
                        ocr_pages=int(f["ocr_pages"]),
                        score=round(score, 5),
                        match_kind="filename",
                        snippet="",
                        size_bytes=int(f["size_bytes"]),
                        mtime_ns=int(f["mtime_ns"]),
                    )
                )

        # Apply weak-tail pruning to content/FTS candidates before adding direct
        # filename results, so one exact name cannot disable this cutoff.
        scored_results.sort(key=lambda r: r.score, reverse=True)
        if len(scored_results) > 1 and scored_results[0].score >= 0.030:
            cutoff = scored_results[0].score * 0.52
            scored_results = [r for r in scored_results if r.score >= cutoff]

        if filename_results:
            by_file_id = {result.file_id: result for result in scored_results}
            by_file_id.update({result.file_id: result for result in filename_results})
            scored_results = list(by_file_id.values())

        scored_results.sort(key=lambda r: r.score, reverse=True)
        return scored_results[:limit]
