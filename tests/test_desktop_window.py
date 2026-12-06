"""Phase 1 automated tests for the PySide6 SmartVault Desktop Window & Drag-and-Drop helpers."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtWidgets import QApplication

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.drag_drop import build_file_mime_data, extract_dropped_folders
from sfs.desktop.main_window import SmartVaultWindow
from tests.conftest import CountingVisionEmbedder
from tests.test_docs_ocr import MockTextEmbedder


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture()
def window_container(tmp_path: Path):
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    c = SfsContainer(
        settings=settings,
        vision_embedder=CountingVisionEmbedder(),
        text_embedder=MockTextEmbedder(),
    )
    yield c
    c.close()


def test_extract_dropped_folders_filters_files_and_deduplicates(tmp_path: Path) -> None:
    folder_a = tmp_path / "Photos"
    folder_b = tmp_path / "Docs"
    plain_file = tmp_path / "note.txt"
    folder_a.mkdir()
    folder_b.mkdir()
    plain_file.write_text("hello", encoding="utf-8")

    mime = QMimeData()
    mime.setUrls(
        [
            QUrl.fromLocalFile(str(folder_a)),
            QUrl.fromLocalFile(str(plain_file)),
            QUrl.fromLocalFile(str(folder_a)),
            QUrl.fromLocalFile(str(folder_b)),
        ]
    )

    folders = extract_dropped_folders(mime)
    assert folders == [str(folder_a.resolve()), str(folder_b.resolve())]


def test_build_file_mime_data_creates_native_local_urls(tmp_path: Path) -> None:
    f1 = tmp_path / "invoice.pdf"
    f1.write_bytes(b"%PDF-1.4")
    missing = tmp_path / "does_not_exist.pdf"

    mime = build_file_mime_data([f1, missing])
    assert mime.hasUrls()
    urls = mime.urls()
    assert len(urls) == 1
    assert Path(urls[0].toLocalFile()).resolve() == f1.resolve()
    assert str(f1.resolve()) in mime.text()


def test_smartvault_window_navigation_history_and_counts(qapp, test_container) -> None:
    win = SmartVaultWindow(test_container)
    try:
        assert win._crumb_lbl.text() == "Home"
        assert not win._btn_back.isEnabled()
        assert not win._btn_fwd.isEnabled()

        win.navigate_to("folders")
        assert win._crumb_lbl.text() == "Indexed Folders"
        assert win._btn_back.isEnabled()
        assert not win._btn_fwd.isEnabled()

        win.go_back()
        assert win._crumb_lbl.text() == "Home"
        assert not win._btn_back.isEnabled()
        assert win._btn_fwd.isEnabled()

        win.go_forward()
        assert win._crumb_lbl.text() == "Indexed Folders"

        win.set_engine_ready(True)
        assert win._status_pill.text() == "Ready"
        assert win._status_pill.property("state") == "ready"

        win.refresh_counts()
        assert "photos" in win._meter_counts.text()
        assert "docs" in win._meter_counts.text()
    finally:
        win.close()


def test_folders_view_remove_photo_and_doc_roots_refreshes_immediately(
    qapp, window_container, sample_images_dir, tmp_path: Path
) -> None:
    """Regression test: removing a Photo or Doc root must sync monitor cleanly and vanish immediately."""
    docs_dir = tmp_path / "sample_docs"
    docs_dir.mkdir()
    (docs_dir / "receipt.txt").write_text("Electricity Bill Account 99812 Total Rs 1450", encoding="utf-8")

    window_container.monitor.start()
    window_container.pipeline.index_directory(sample_images_dir["root"], recursive=True)
    window_container.doc_pipeline.index_directory(docs_dir, recursive=True)

    win = SmartVaultWindow(window_container)
    try:
        win.navigate_to("folders")
        fv = win.folders_view

        assert fv._photo_list.count() == 1
        assert fv._doc_list.count() == 1
        assert "3 photos" in fv._photo_count_lbl.text()
        assert "1 doc" in fv._doc_count_lbl.text()
        assert "1 chunks" in fv._doc_count_lbl.text()

        # Remove Doc root -> must disappear immediately without changing tabs
        fv._doc_list.setCurrentRow(0)
        fv._remove_doc_root()
        assert fv._doc_list.count() == 0
        assert "0 docs • 0 chunks" in fv._doc_count_lbl.text()
        assert "0 docs" in win._meter_counts.text()

        # Remove Photo root -> must call monitor.sync_roots() (no AttributeError) & disappear immediately
        fv._photo_list.setCurrentRow(0)
        fv._remove_photo_root()
        assert fv._photo_list.count() == 0
        assert "0 photos" in fv._photo_count_lbl.text()
        assert "0 photos • 0 docs" == win._meter_counts.text()
    finally:
        win.close()
        window_container.monitor.stop()


def test_folders_view_live_progress_poll_updates_counts_and_banner(
    qapp, window_container, tmp_path: Path
) -> None:
    """Regression test: _poll_live_progress updates per-panel doc/chunk progress bars and sidebar meter live."""
    docs_dir = tmp_path / "live_docs"
    docs_dir.mkdir()
    (docs_dir / "notes.txt").write_text("Quarterly budget and invoice summary for 2026.", encoding="utf-8")
    window_container.doc_pipeline.index_directory(docs_dir, recursive=True)

    win = SmartVaultWindow(window_container)
    try:
        fv = win.folders_view
        with window_container.doc_pipeline._lock:
            window_container.doc_pipeline._indexing = True
            window_container.doc_pipeline._processed = 1
            window_container.doc_pipeline._total_to_index = 4
            window_container.doc_pipeline._current_file = str(docs_dir / "notes.txt")

        fv._poll_live_progress()

        assert "1/4" in fv._doc_count_lbl.text()
        assert "1 chunks" in fv._doc_count_lbl.text()
        assert "notes.txt" in fv._doc_prog_lbl.text()
        assert fv._doc_prog_bar.maximum() == 4
        assert fv._doc_prog_bar.value() == 1
        assert "1 docs" in win._meter_counts.text()
    finally:
        with window_container.doc_pipeline._lock:
            window_container.doc_pipeline._indexing = False
            window_container.doc_pipeline._current_file = None
        win.close()


def test_photo_and_doc_indexing_run_in_parallel_independently(
    qapp, window_container, tmp_path: Path, monkeypatch
) -> None:
    """Regression test: Photo indexing and Document indexing must execute simultaneously on separate threads."""
    import threading
    import time

    photo_dir = tmp_path / "p_dir"
    doc_dir = tmp_path / "d_dir"
    photo_dir.mkdir()
    doc_dir.mkdir()

    # A 2-party barrier will ONLY succeed if both workers run concurrently at the exact same time!
    barrier = threading.Barrier(2, timeout=5.0)
    thread_ids: dict[str, int] = {}

    def _fake_photo_index(folder, recursive=True):
        thread_ids["photos"] = threading.get_ident()
        barrier.wait()
        return {"indexed": 2, "skipped": 0}

    def _fake_doc_index(folder, recursive=True):
        thread_ids["docs"] = threading.get_ident()
        barrier.wait()
        return {"indexed": 3, "skipped": 0, "failed": 0}

    monkeypatch.setattr(window_container.pipeline, "index_directory", _fake_photo_index)
    monkeypatch.setattr(window_container.doc_pipeline, "index_directory", _fake_doc_index)

    win = SmartVaultWindow(window_container)
    try:
        fv = win.folders_view
        fv.enqueue_folders([str(doc_dir)], "docs")
        fv.enqueue_folders([str(photo_dir)], "photos")

        # Both independent workers must be active at the same time
        assert fv._doc_worker is not None
        assert fv._photo_worker is not None

        deadline = time.monotonic() + 6.0
        while (fv._doc_worker is not None or fv._photo_worker is not None) and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.02)

        assert fv._doc_worker is None
        assert fv._photo_worker is None
        assert "photos" in thread_ids and "docs" in thread_ids
        assert thread_ids["photos"] != thread_ids["docs"]
    finally:
        win.close()


def test_reconcile_worker_runs_photo_and_doc_reconcile_in_parallel(
    qapp, window_container, monkeypatch
) -> None:
    """Regression test: Re-sync All Folders runs Photo and Document reconciliation concurrently."""
    import threading
    import time

    barrier = threading.Barrier(2, timeout=5.0)
    tids: dict[str, int] = {}

    def _rec_photos():
        tids["photos"] = threading.get_ident()
        barrier.wait()
        return {"reconciled": 0}

    def _rec_docs():
        tids["docs"] = threading.get_ident()
        barrier.wait()
        return {"reconciled": 0}

    monkeypatch.setattr(window_container.reconciler, "reconcile_all_roots", _rec_photos)
    monkeypatch.setattr(window_container.doc_pipeline, "reconcile_all_roots", _rec_docs)

    win = SmartVaultWindow(window_container)
    try:
        fv = win.folders_view
        fv.reconcile_all()
        deadline = time.monotonic() + 6.0
        while fv._reconcile_worker is not None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.02)

        assert fv._reconcile_worker is None
        assert "photos" in tids and "docs" in tids
        assert tids["photos"] != tids["docs"]
    finally:
        win.close()


def test_background_worker_survives_deleted_root_without_foreign_key_crash(
    test_container, sample_images_dir
) -> None:
    """Regression test: deleting a watched root while a file is queued must not crash sfs-index-worker."""
    canon_root = test_container.platform.normalize_path(sample_images_dir["root"])
    root = test_container.root_repo.add_root(canon_root, recursive=True)
    deleted_root_id = root.id

    test_container.pipeline.start_worker()
    try:
        # Remove the root first, then enqueue a stale event referencing the deleted root_id
        test_container.root_repo.remove_root(deleted_root_id, purge_files=True)
        test_container.pipeline.enqueue_path(sample_images_dir["sunset"], root_id=deleted_root_id, force=True)
        assert test_container.pipeline.wait_until_idle(timeout=5.0)

        # Worker thread must still be alive and zero orphan rows inserted
        assert test_container.pipeline._worker_thread is not None
        assert test_container.pipeline._worker_thread.is_alive()
        assert test_container.pipeline.get_status().total_indexed_files == 0
    finally:
        test_container.pipeline.stop_worker()


def test_sigint_handler_closes_window_and_triggers_quit(qapp, window_container) -> None:
    """Regression test: Ctrl+C (SIGINT) closes SmartVaultWindow and triggers app quit on the Qt main thread."""
    import signal
    import time
    from sfs.desktop.app import install_sigint_quit

    prev_handler = signal.getsignal(signal.SIGINT)
    win = SmartVaultWindow(window_container)
    win.show()
    quit_called = {"value": False}

    timer, interrupted, handler = install_sigint_quit(
        qapp,
        win,
        interval_ms=20,
        on_quit=lambda: quit_called.__setitem__("value", True),
    )
    try:
        # Simulate Ctrl+C arriving from Windows terminal
        handler(signal.SIGINT, None)
        assert interrupted["flag"] is True

        deadline = time.monotonic() + 2.0
        while not quit_called["value"] and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)

        assert quit_called["value"] is True
        assert not win.isVisible()
    finally:
        timer.stop()
        signal.signal(signal.SIGINT, prev_handler)
        win.close()
