"""Minimal repositories for pure visual semantic image storage and retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import sqlite_vec

from sfs.core.types import FileRecord, WatchRoot
from sfs.storage.db import Database


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _serialize_vec(vec: np.ndarray | Sequence[float]) -> bytes:
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    return sqlite_vec.serialize_float32(arr.tolist())


@dataclass
class NewContentPayload:
    """Unique image content saved once in `contents` + `vec_image`."""

    content_hash: str
    size_bytes: int
    width: int | None
    height: int | None
    vision_embedding: np.ndarray


@dataclass
class FileLinkPayload:
    """Image file path on disk pointing to its shared `content_hash`."""

    root_id: int | None
    path: str
    parent_dir: str
    filename: str
    ext: str
    size_bytes: int
    mtime_ns: int
    volume_id: int | None
    file_index: int | None
    content_hash: str


class WatchRootRepository:
    """CRUD operations for watched filesystem root directories."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add_root(self, canonical_path: str, recursive: bool = True) -> WatchRoot:
        now = _utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO watched_roots(path, recursive, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET recursive = excluded.recursive
                """,
                (canonical_path, int(recursive), now),
            )
            row = conn.execute(
                "SELECT id, path, recursive, created_at FROM watched_roots WHERE path = ?",
                (canonical_path,),
            ).fetchone()
        return WatchRoot(
            id=row["id"],
            path=row["path"],
            recursive=bool(row["recursive"]),
            created_at=row["created_at"],
        )

    def list_roots(self) -> list[WatchRoot]:
        rows = self.db.get_conn().execute(
            "SELECT id, path, recursive, created_at FROM watched_roots ORDER BY id"
        ).fetchall()
        return [
            WatchRoot(
                id=r["id"],
                path=r["path"],
                recursive=bool(r["recursive"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def remove_root(self, root_id: int, purge_files: bool = False) -> bool:
        with self.db.transaction() as conn:
            if purge_files:
                file_ids = [
                    r["id"]
                    for r in conn.execute(
                        "SELECT id FROM files WHERE root_id = ?", (root_id,)
                    ).fetchall()
                ]
                for fid in file_ids:
                    FileRepository._delete_file_in_tx(conn, fid)
            cur = conn.execute("DELETE FROM watched_roots WHERE id = ?", (root_id,))
            return cur.rowcount > 0


_FILE_JOIN_SQL = """
SELECT
    f.id, f.root_id, f.content_id, f.path, f.parent_dir, f.filename, f.ext,
    f.size_bytes, f.mtime_ns, f.volume_id, f.file_index, f.status,
    c.content_hash, c.width, c.height, c.indexed_at
FROM files f
JOIN contents c ON c.id = f.content_id
"""


class FileRepository:
    """Atomic persistence for shared image contents and file path mappings."""

    def __init__(self, db: Database) -> None:
        self.db = db

    @staticmethod
    def _row_to_record(row: Any) -> FileRecord:
        return FileRecord(
            id=int(row["id"]),
            root_id=row["root_id"],
            content_id=int(row["content_id"]),
            path=row["path"],
            parent_dir=row["parent_dir"],
            filename=row["filename"],
            ext=row["ext"],
            size_bytes=int(row["size_bytes"]),
            mtime_ns=int(row["mtime_ns"]),
            volume_id=row["volume_id"],
            file_index=row["file_index"],
            content_hash=row["content_hash"],
            width=row["width"],
            height=row["height"],
            status=row["status"],
            indexed_at=row["indexed_at"],
        )

    @staticmethod
    def _gc_content_if_unused_in_tx(conn: Any, content_id: int) -> None:
        ref_count = conn.execute(
            "SELECT COUNT(*) AS c FROM files WHERE content_id = ?", (content_id,)
        ).fetchone()["c"]
        if ref_count > 0:
            return
        conn.execute("DELETE FROM vec_image WHERE content_id = ?", (content_id,))
        conn.execute("DELETE FROM contents WHERE id = ?", (content_id,))

    @classmethod
    def _delete_file_in_tx(cls, conn: Any, file_id: int) -> bool:
        row = conn.execute("SELECT content_id FROM files WHERE id = ?", (file_id,)).fetchone()
        if row is None:
            return False
        content_id = int(row["content_id"])
        conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
        cls._gc_content_if_unused_in_tx(conn, content_id)
        return True

    def get_content_id_by_hash(self, content_hash: str) -> int | None:
        row = self.db.get_conn().execute(
            "SELECT id FROM contents WHERE content_hash = ?", (content_hash,)
        ).fetchone()
        return int(row["id"]) if row else None

    def commit_batch(
        self,
        new_contents: Sequence[NewContentPayload],
        file_links: Sequence[FileLinkPayload],
    ) -> list[int]:
        """Atomically insert new unique image contents + link all file paths in one transaction."""
        now = _utc_now_iso()
        file_ids: list[int] = []

        with self.db.transaction() as conn:
            hash_to_cid: dict[str, int] = {}

            for item in new_contents:
                existing_c = conn.execute(
                    "SELECT id FROM contents WHERE content_hash = ?", (item.content_hash,)
                ).fetchone()
                if existing_c is not None:
                    hash_to_cid[item.content_hash] = int(existing_c["id"])
                    continue

                cur = conn.execute(
                    """
                    INSERT INTO contents(content_hash, size_bytes, width, height, indexed_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (item.content_hash, item.size_bytes, item.width, item.height, now),
                )
                cid = int(cur.lastrowid)
                hash_to_cid[item.content_hash] = cid
                conn.execute(
                    "INSERT INTO vec_image(content_id, embedding) VALUES (?, ?)",
                    (cid, _serialize_vec(item.vision_embedding)),
                )

            for link in file_links:
                cid = hash_to_cid.get(link.content_hash)
                if cid is None:
                    row = conn.execute(
                        "SELECT id FROM contents WHERE content_hash = ?", (link.content_hash,)
                    ).fetchone()
                    if row is None:
                        continue
                    cid = int(row["id"])
                    hash_to_cid[link.content_hash] = cid

                existing_f = conn.execute(
                    "SELECT id, content_id FROM files WHERE path = ?", (link.path,)
                ).fetchone()
                if existing_f is not None:
                    fid = int(existing_f["id"])
                    old_cid = int(existing_f["content_id"])
                    conn.execute(
                        """
                        UPDATE files
                        SET root_id = COALESCE(?, root_id),
                            content_id = ?,
                            parent_dir = ?,
                            filename = ?,
                            ext = ?,
                            size_bytes = ?,
                            mtime_ns = ?,
                            volume_id = ?,
                            file_index = ?,
                            status = 'indexed'
                        WHERE id = ?
                        """,
                        (
                            link.root_id,
                            cid,
                            link.parent_dir,
                            link.filename,
                            link.ext,
                            link.size_bytes,
                            link.mtime_ns,
                            link.volume_id,
                            link.file_index,
                            fid,
                        ),
                    )
                    if old_cid != cid:
                        self._gc_content_if_unused_in_tx(conn, old_cid)
                else:
                    cur = conn.execute(
                        """
                        INSERT INTO files(
                            root_id, content_id, path, parent_dir, filename, ext,
                            size_bytes, mtime_ns, volume_id, file_index, status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'indexed')
                        """,
                        (
                            link.root_id,
                            cid,
                            link.path,
                            link.parent_dir,
                            link.filename,
                            link.ext,
                            link.size_bytes,
                            link.mtime_ns,
                            link.volume_id,
                            link.file_index,
                        ),
                    )
                    fid = int(cur.lastrowid)
                file_ids.append(fid)

        return file_ids

    def get_by_id(self, file_id: int) -> FileRecord | None:
        row = self.db.get_conn().execute(
            _FILE_JOIN_SQL + " WHERE f.id = ?", (file_id,)
        ).fetchone()
        return self._row_to_record(row) if row else None

    def get_by_path(self, canonical_path: str) -> FileRecord | None:
        row = self.db.get_conn().execute(
            _FILE_JOIN_SQL + " WHERE f.path = ?", (canonical_path,)
        ).fetchone()
        return self._row_to_record(row) if row else None

    def find_by_ntfs_id(self, volume_id: int | None, file_index: int | None) -> FileRecord | None:
        if not volume_id or not file_index:
            return None
        row = self.db.get_conn().execute(
            _FILE_JOIN_SQL + " WHERE f.volume_id = ? AND f.file_index = ? LIMIT 1",
            (volume_id, file_index),
        ).fetchone()
        return self._row_to_record(row) if row else None

    def find_by_hash_and_size(self, content_hash: str, size_bytes: int) -> list[FileRecord]:
        rows = self.db.get_conn().execute(
            _FILE_JOIN_SQL + " WHERE c.content_hash = ? AND f.size_bytes = ?",
            (content_hash, size_bytes),
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def get_files_for_content_id(self, content_id: int) -> list[FileRecord]:
        rows = self.db.get_conn().execute(
            _FILE_JOIN_SQL + " WHERE f.content_id = ?", (content_id,)
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def list_files_under_prefix(self, root_prefix: str) -> list[FileRecord]:
        norm_prefix = os.path.normcase(root_prefix.rstrip("\\/")) + os.sep
        rows = self.db.get_conn().execute(_FILE_JOIN_SQL).fetchall()
        matched: list[FileRecord] = []
        for r in rows:
            norm_path = os.path.normcase(r["path"])
            if norm_path.startswith(norm_prefix) or norm_path == norm_prefix.rstrip(os.sep):
                matched.append(self._row_to_record(r))
        return matched

    def update_file_path(
        self,
        file_id: int,
        new_path: str,
        new_parent_dir: str,
        new_filename: str,
        *,
        volume_id: int | None = None,
        file_index: int | None = None,
    ) -> None:
        """Update file path/filename in place with ZERO vector or content changes."""
        with self.db.transaction() as conn:
            collision = conn.execute(
                "SELECT id FROM files WHERE path = ? AND id != ?", (new_path, file_id)
            ).fetchone()
            if collision is not None:
                self._delete_file_in_tx(conn, int(collision["id"]))

            conn.execute(
                """
                UPDATE files
                SET path = ?,
                    parent_dir = ?,
                    filename = ?,
                    ext = ?,
                    volume_id = COALESCE(?, volume_id),
                    file_index = COALESCE(?, file_index)
                WHERE id = ?
                """,
                (
                    new_path,
                    new_parent_dir,
                    new_filename,
                    Path(new_filename).suffix.lower(),
                    volume_id,
                    file_index,
                    file_id,
                ),
            )

    def batch_rename_directory(self, old_dir: str, new_dir: str) -> int:
        old_clean = old_dir.rstrip("\\/")
        new_clean = new_dir.rstrip("\\/")
        old_prefix_norm = os.path.normcase(old_clean) + os.sep

        updated = 0
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT id, path FROM files").fetchall()
            for r in rows:
                p = r["path"]
                if os.path.normcase(p).startswith(old_prefix_norm):
                    suffix = p[len(old_clean) :]
                    updated_path = new_clean + suffix
                    updated_parent = str(Path(updated_path).parent)
                    collision = conn.execute(
                        "SELECT id FROM files WHERE path = ? AND id != ?",
                        (updated_path, r["id"]),
                    ).fetchone()
                    if collision is not None:
                        self._delete_file_in_tx(conn, int(collision["id"]))
                    conn.execute(
                        "UPDATE files SET path = ?, parent_dir = ? WHERE id = ?",
                        (updated_path, updated_parent, r["id"]),
                    )
                    updated += 1
        return updated

    def delete_file(self, file_id: int) -> bool:
        with self.db.transaction() as conn:
            return self._delete_file_in_tx(conn, file_id)

    def delete_by_path(self, canonical_path: str) -> bool:
        rec = self.get_by_path(canonical_path)
        if rec is None:
            return False
        return self.delete_file(rec.id)

    def get_counts(self) -> dict[str, int]:
        conn = self.db.get_conn()
        total_files = conn.execute("SELECT COUNT(*) AS c FROM files").fetchone()["c"]
        unique_contents = conn.execute("SELECT COUNT(*) AS c FROM contents").fetchone()["c"]
        return {"files": int(total_files), "contents": int(unique_contents)}


class SearchRepository:
    """Pure visual cosine KNN query against `vec_image`."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def knn_vision(self, query_vec: np.ndarray, k: int = 30) -> list[dict[str, Any]]:
        conn = self.db.get_conn()
        total = conn.execute("SELECT COUNT(*) AS c FROM vec_image").fetchone()["c"]
        if total == 0:
            return []
        eff_k = min(int(k), int(total))
        rows = conn.execute(
            """
            SELECT content_id, distance
            FROM vec_image
            WHERE embedding MATCH ? AND k = ?
            ORDER BY distance ASC
            """,
            (_serialize_vec(query_vec), eff_k),
        ).fetchall()
        return [{"content_id": int(r["content_id"]), "distance": float(r["distance"])} for r in rows]
