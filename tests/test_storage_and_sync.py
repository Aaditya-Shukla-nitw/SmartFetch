"""Tests for shared visual contents + files schema, path updates, GC deletes, and legacy reset."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import numpy as np

from sfs.container import SfsContainer
from sfs.storage.db import Database
from sfs.storage.repositories import FileLinkPayload, NewContentPayload


def test_shared_contents_path_updates_and_gc(
    test_container: SfsContainer, tmp_path: Path
) -> None:
    repo = test_container.file_repo
    v_emb = np.zeros(16, dtype=np.float32)
    v_emb[1] = 1.0

    content_hash = "deadbeef" * 8
    p1 = str(tmp_path / "Photos" / "suit_old.png")
    p2 = str(tmp_path / "Backup" / "suit_copy.png")

    fid1, fid2 = repo.commit_batch(
        new_contents=[
            NewContentPayload(
                content_hash=content_hash,
                dhash=123456789,
                size_bytes=4096,
                width=800,
                height=500,
                vision_embedding=v_emb,
            )
        ],
        file_links=[
            FileLinkPayload(
                root_id=None,
                path=p1,
                parent_dir=str(tmp_path / "Photos"),
                filename="suit_old.png",
                ext=".png",
                size_bytes=4096,
                mtime_ns=1_700_000_000_000_000_000,
                volume_id=101,
                file_index=999888,
                content_hash=content_hash,
            ),
            FileLinkPayload(
                root_id=None,
                path=p2,
                parent_dir=str(tmp_path / "Backup"),
                filename="suit_copy.png",
                ext=".png",
                size_bytes=4096,
                mtime_ns=1_700_000_000_000_000_000,
                volume_id=101,
                file_index=999889,
                content_hash=content_hash,
            ),
        ],
    )
    assert repo.get_counts() == {"files": 2, "contents": 1}

    found = repo.find_by_ntfs_id(101, 999888)
    assert found is not None and found.id == fid1

    renamed = str(tmp_path / "Photos" / "suit_2026.png")
    repo.update_file_path(fid1, renamed, str(tmp_path / "Photos"), "suit_2026.png")
    assert repo.get_by_id(fid1).path == renamed

    new_dir = str(tmp_path / "Portraits")
    assert repo.batch_rename_directory(str(tmp_path / "Photos"), new_dir) == 1
    assert repo.get_by_id(fid1).path == str(Path(new_dir) / "suit_2026.png")

    # Delete file 1 -> file 2 still references shared content
    assert repo.delete_file(fid1) is True
    conn = test_container.db.get_conn()
    assert conn.execute("SELECT COUNT(*) FROM contents").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM vec_image_bin").fetchone()[0] == 1

    # Delete file 2 -> last reference gone, content + binary vector cleanly deleted
    assert repo.delete_file(fid2) is True
    assert conn.execute("SELECT COUNT(*) FROM contents").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM vec_image_bin").fetchone()[0] == 0


def test_legacy_db_auto_backs_up_and_resets(tmp_path: Path) -> None:
    legacy_db = tmp_path / "sfs.db"
    conn = sqlite3.connect(str(legacy_db))
    conn.execute("CREATE TABLE files (id INTEGER PRIMARY KEY, path TEXT UNIQUE)")
    conn.commit()
    conn.close()

    db = Database(legacy_db, vision_dim=16, vision_model_id="mock-mobileclip-16d")
    try:
        assert (tmp_path / "sfs.db.bak").exists()
        cols = {r["name"] for r in db.get_conn().execute("PRAGMA table_info(files)").fetchall()}
        assert "content_id" in cols
    finally:
        db.close()
