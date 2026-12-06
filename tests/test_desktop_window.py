"""Phase 1 automated tests for the PySide6 SmartVault Desktop Window & Drag-and-Drop helpers."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtWidgets import QApplication

from sfs.desktop.drag_drop import build_file_mime_data, extract_dropped_folders
from sfs.desktop.main_window import SmartVaultWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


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
