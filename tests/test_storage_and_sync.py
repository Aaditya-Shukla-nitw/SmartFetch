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


def test_unsigned_64bit_ntfs_file_id_stores_cleanly_in_sqlite(test_container, tmp_path: Path) -> None:
    """Regression test: NTFS/ReFS volumes can have bit-63-set unsigned 64-bit st_ino/st_dev (> 2^63-1)."""
    from types import SimpleNamespace
    from unittest.mock import patch

    from sfs.platform.windows import WindowsPlatformAdapter

    sample = tmp_path / "high_ino.txt"
    sample.write_text("hello", encoding="utf-8")

    fake_stat = SimpleNamespace(
        st_dev=(1 << 63) + 42,
        st_ino=(1 << 63) + 9876543210,
        st_size=5,
        st_mtime_ns=1_700_000_000_000_000_000,
    )
    adapter = WindowsPlatformAdapter()
    with patch("sfs.platform.windows.os.stat", return_value=fake_stat):
        ident = adapter.get_file_identity(sample)

    assert ident.volume_id is not None and -(1 << 63) <= ident.volume_id < (1 << 63)
    assert ident.file_index is not None and -(1 << 63) <= ident.file_index < (1 << 63)

    # Must store and look up in real SQLite without OverflowError
    root = test_container.root_repo.add_root(str(tmp_path), recursive=True)
    v_emb = np.ones(16, dtype=np.float32)
    v_emb /= np.linalg.norm(v_emb)
    (fid,) = test_container.file_repo.commit_batch(
        new_contents=[
            NewContentPayload(
                content_hash="b" * 64,
                dhash=None,
                size_bytes=ident.size_bytes,
                width=100,
                height=100,
                vision_embedding=v_emb,
            )
        ],
        file_links=[
            FileLinkPayload(
                root_id=root.id,
                path=str(sample),
                parent_dir=str(tmp_path),
                filename=sample.name,
                ext=".txt",
                size_bytes=ident.size_bytes,
                mtime_ns=ident.mtime_ns,
                volume_id=ident.volume_id,
                file_index=ident.file_index,
                content_hash="b" * 64,
            )
        ],
    )
    found = test_container.file_repo.find_by_ntfs_id(ident.volume_id, ident.file_index)
    assert found is not None and found.id == fid


def test_unicode_readonly_and_empty_files_index_cleanly(tmp_path: Path):
    """Edge-case regression: Unicode/emoji filenames, 0-byte files, and read-only files must not crash."""
    import stat

    from sfs.config import Settings
    from sfs.container import SfsContainer
    from tests.conftest import CountingVisionEmbedder
    from tests.test_docs_ocr import MockTextEmbedder

    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    container = SfsContainer(
        settings=settings,
        vision_embedder=CountingVisionEmbedder(),
        text_embedder=MockTextEmbedder(),
    )

    docs_dir = tmp_path / "café_docs_📂"
    docs_dir.mkdir()
    unicode_txt = docs_dir / "résumé_日本語_📄.txt"
    unicode_txt.write_text("Quarterly budget forecast for Tokyo office 2026.", encoding="utf-8")

    empty_txt = docs_dir / "empty_notes.txt"
    empty_txt.write_bytes(b"")

    readonly_txt = docs_dir / "readonly_policy.txt"
    readonly_txt.write_text("Strict offline privacy policy document.", encoding="utf-8")
    readonly_txt.chmod(stat.S_IREAD)

    try:
        container.doc_pipeline.index_directory(docs_dir)
        assert container.doc_repo.count_files() >= 2

        hits = container.doc_search_engine.search("Tokyo budget forecast", limit=5)
        assert any(h.filename == unicode_txt.name for h in hits)

        ro_hits = container.doc_search_engine.search("offline privacy policy", limit=5)
        assert any(h.filename == readonly_txt.name for h in ro_hits)
    finally:
        # Restore write bit so pytest tmp_path cleanup succeeds on Windows
        readonly_txt.chmod(stat.S_IWRITE | stat.S_IREAD)
        container.close()
