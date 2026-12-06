"""SQLite repositories for the separate Documents & OCR subsystem."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import numpy as np

from sfs.docs.types import DocDetail, DocRoot, TextChunk
from sfs.storage.db import Database


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _pack_binary(vec: np.ndarray) -> bytes:
    """Pack a normalized float vector into 1-bit binary bytes (sign > 0)."""
    bits = (np.asarray(vec, dtype=np.float32) > 0.0).astype(np.uint8)
    return np.packbits(bits, bitorder="little").tobytes()


def _pack_f16(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float16).tobytes()


def _sanitize_fts_query(raw: str) -> str:
    """Convert a free-form user query into a safe FTS5 OR-query preserving alphanumeric IDs."""
    tokens = re.findall(r"[A-Za-z0-9_]+", raw)
    if not tokens:
        return ""
    # Prefix-match tokens >= 3 chars so partial codes like "INV884" match "INV88412"
    parts = [f'"{t}"*' if len(t) >= 3 else f'"{t}"' for t in tokens[:16]]
    return " OR ".join(parts)


class DocRootRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def add_root(self, path: str, recursive: bool = True) -> DocRoot:
        now = _utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO doc_roots(path, recursive, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET recursive = excluded.recursive
                """,
                (path, int(recursive), now),
            )
            row = conn.execute("SELECT * FROM doc_roots WHERE path = ?", (path,)).fetchone()
        return DocRoot(
            id=row["id"],
            path=row["path"],
            recursive=bool(row["recursive"]),
            created_at=row["created_at"],
        )

    def list_roots(self) -> list[DocRoot]:
        rows = self.db.get_conn().execute("SELECT * FROM doc_roots ORDER BY id ASC").fetchall()
        return [
            DocRoot(
                id=r["id"],
                path=r["path"],
                recursive=bool(r["recursive"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def remove_root(self, root_id: int) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM doc_roots WHERE id = ?", (root_id,))
            return cur.rowcount > 0


class DocRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get_content_by_hash(self, content_hash: str) -> int | None:
        row = self.db.get_conn().execute(
            "SELECT id FROM doc_contents WHERE content_hash = ?", (content_hash,)
        ).fetchone()
        return int(row["id"]) if row else None

    def get_file_by_path(self, path: str) -> dict[str, Any] | None:
        row = self.db.get_conn().execute(
            "SELECT * FROM doc_files WHERE path = ?", (path,)
        ).fetchone()
        return dict(row) if row else None

    def insert_content_and_chunks(
        self,
        *,
        content_hash: str,
        doc_type: str,
        page_count: int,
        ocr_pages: int,
        full_text: str,
        filename: str,
        chunks: list[TextChunk],
        embeddings: np.ndarray,
    ) -> int:
        now = _utc_now()
        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT id FROM doc_contents WHERE content_hash = ?", (content_hash,)
            ).fetchone()
            if existing is not None:
                return int(existing["id"])

            cur = conn.execute(
                """
                INSERT INTO doc_contents(
                    content_hash, doc_type, page_count, char_count, ocr_pages, full_text, indexed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    content_hash,
                    doc_type,
                    int(page_count),
                    len(full_text),
                    int(ocr_pages),
                    full_text,
                    now,
                ),
            )
            content_id = int(cur.lastrowid)

            for idx, chunk in enumerate(chunks):
                vec = embeddings[idx]
                c_cur = conn.execute(
                    """
                    INSERT INTO doc_chunks(content_id, page_num, chunk_index, text, embedding_f16)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        content_id,
                        int(chunk.page_num),
                        int(chunk.chunk_index),
                        chunk.text,
                        _pack_f16(vec),
                    ),
                )
                chunk_id = int(c_cur.lastrowid)
                conn.execute(
                    "INSERT INTO doc_chunks_fts(rowid, text, filename) VALUES (?, ?, ?)",
                    (chunk_id, chunk.text, filename),
                )
                conn.execute(
                    "INSERT INTO vec_doc_bin(chunk_id, embedding) VALUES (?, vec_bit(?))",
                    (chunk_id, _pack_binary(vec)),
                )
            return content_id

    def upsert_file(
        self,
        *,
        root_id: int | None,
        content_id: int,
        path: str,
        parent_dir: str,
        filename: str,
        ext: str,
        size_bytes: int,
        mtime_ns: int,
        volume_id: int | None = None,
        file_index: int | None = None,
    ) -> int:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO doc_files(
                    root_id, content_id, path, parent_dir, filename, ext,
                    size_bytes, mtime_ns, volume_id, file_index, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'indexed')
                ON CONFLICT(path) DO UPDATE SET
                    root_id = COALESCE(excluded.root_id, doc_files.root_id),
                    content_id = excluded.content_id,
                    parent_dir = excluded.parent_dir,
                    filename = excluded.filename,
                    ext = excluded.ext,
                    size_bytes = excluded.size_bytes,
                    mtime_ns = excluded.mtime_ns,
                    volume_id = excluded.volume_id,
                    file_index = excluded.file_index,
                    status = 'indexed'
                """,
                (
                    root_id,
                    content_id,
                    path,
                    parent_dir,
                    filename,
                    ext.lower(),
                    size_bytes,
                    mtime_ns,
                    volume_id,
                    file_index,
                ),
            )
            row = conn.execute("SELECT id FROM doc_files WHERE path = ?", (path,)).fetchone()
            return int(row["id"])

    def get_file_by_id(self, file_id: int) -> dict[str, Any] | None:
        row = self.db.get_conn().execute(
            "SELECT * FROM doc_files WHERE id = ?", (file_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_detail(self, file_id: int) -> DocDetail | None:
        row = self.db.get_conn().execute(
            """
            SELECT f.id, f.path, f.filename, f.size_bytes, f.mtime_ns,
                   c.doc_type, c.page_count, c.ocr_pages, c.char_count, c.full_text
            FROM doc_files f
            JOIN doc_contents c ON c.id = f.content_id
            WHERE f.id = ?
            """,
            (file_id,),
        ).fetchone()
        if row is None:
            return None
        return DocDetail(
            file_id=row["id"],
            path=row["path"],
            filename=row["filename"],
            doc_type=row["doc_type"],
            page_count=row["page_count"],
            ocr_pages=row["ocr_pages"],
            char_count=row["char_count"],
            size_bytes=row["size_bytes"],
            mtime_ns=row["mtime_ns"],
            full_text=row["full_text"],
        )

    def count_files(self) -> int:
        row = self.db.get_conn().execute("SELECT COUNT(*) AS c FROM doc_files").fetchone()
        return int(row["c"]) if row else 0

    def count_chunks(self) -> int:
        row = self.db.get_conn().execute("SELECT COUNT(*) AS c FROM doc_chunks").fetchone()
        return int(row["c"]) if row else 0

    def search_fts(self, query: str, limit: int = 40) -> list[dict[str, Any]]:
        fts_query = _sanitize_fts_query(query)
        if not fts_query:
            return []
        try:
            rows = self.db.get_conn().execute(
                """
                SELECT
                    ch.id AS chunk_id,
                    ch.content_id,
                    ch.page_num,
                    ch.text,
                    bm25(doc_chunks_fts) AS bm25_score
                FROM doc_chunks_fts
                JOIN doc_chunks ch ON ch.id = doc_chunks_fts.rowid
                WHERE doc_chunks_fts MATCH ?
                ORDER BY bm25_score ASC
                LIMIT ?
                """,
                (fts_query, int(limit)),
            ).fetchall()
        except Exception:
            return []
        return [dict(r) for r in rows]

    def search_vector(
        self, query_vec: np.ndarray, limit: int = 40, candidate_pool: int = 100
    ) -> list[dict[str, Any]]:
        q_f32 = np.asarray(query_vec, dtype=np.float32)
        norm = float(np.linalg.norm(q_f32))
        if norm > 1e-12:
            q_f32 = q_f32 / norm
        q_bin = _pack_binary(q_f32)
        pool_k = max(int(candidate_pool), int(limit))

        conn = self.db.get_conn()
        candidates = conn.execute(
            """
            SELECT chunk_id
            FROM vec_doc_bin
            WHERE embedding MATCH vec_bit(?)
              AND k = ?
            """,
            (q_bin, pool_k),
        ).fetchall()
        if not candidates:
            return []

        chunk_ids = [int(r["chunk_id"]) for r in candidates]
        placeholders = ",".join("?" for _ in chunk_ids)
        rows = conn.execute(
            f"""
            SELECT id AS chunk_id, content_id, page_num, text, embedding_f16
            FROM doc_chunks
            WHERE id IN ({placeholders})
            """,
            chunk_ids,
        ).fetchall()
        if not rows:
            return []

        scored: list[dict[str, Any]] = []
        for r in rows:
            emb = np.frombuffer(r["embedding_f16"], dtype=np.float16).astype(np.float32)
            sim = float(np.dot(emb, q_f32))
            scored.append(
                {
                    "chunk_id": int(r["chunk_id"]),
                    "content_id": int(r["content_id"]),
                    "page_num": int(r["page_num"]),
                    "text": r["text"],
                    "similarity": sim,
                }
            )
        scored.sort(key=lambda x: x["similarity"], reverse=True)
        return scored[:limit]

    def get_files_for_contents(self, content_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        if not content_ids:
            return {}
        placeholders = ",".join("?" for _ in content_ids)
        rows = self.db.get_conn().execute(
            f"""
            SELECT f.id AS file_id, f.content_id, f.path, f.filename, f.size_bytes, f.mtime_ns,
                   c.doc_type, c.page_count, c.ocr_pages
            FROM doc_files f
            JOIN doc_contents c ON c.id = f.content_id
            WHERE f.content_id IN ({placeholders})
            """,
            content_ids,
        ).fetchall()
        out: dict[int, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(int(r["content_id"]), []).append(dict(r))
        return out
