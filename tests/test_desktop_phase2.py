"""Phase 2 automated tests: separated Find/Docs/Images search, List/Grid, Drag-OUT, and honest error banners."""

from __future__ import annotations

import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QDrag, QMouseEvent
from PySide6.QtWidgets import QApplication

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.main_window import SmartVaultWindow
from sfs.desktop.views.find_view import _DocResultRow, _ImageResultCard, _ImageResultRow
from sfs.desktop.workers import SearchBundle
from tests.conftest import CountingVisionEmbedder
from tests.test_docs_ocr import MockTextEmbedder


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture()
def indexed_container(tmp_path: Path, sample_images_dir: dict[str, Path]):
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    c = SfsContainer(
        settings=settings,
        vision_embedder=CountingVisionEmbedder(),
        text_embedder=MockTextEmbedder(),
    )
    c.pipeline.index_directory(sample_images_dir["root"], recursive=True)

    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "electricity_bill.txt").write_text(
        "Monthly electricity utility bill Account INV-77412 Amount Rs 1920", encoding="utf-8"
    )
    (docs_dir / "medical_form.txt").write_text(
        "NCC Cadet Medical Examination Form Part A fitness certificate", encoding="utf-8"
    )
    c.doc_pipeline.index_directory(docs_dir, recursive=True)
    yield c
    c.close()


def _wait_for_seq(qapp: QApplication, fv, target_seq: int, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if fv._last_bundle is not None and fv._last_bundle.seq_id == target_seq:
            return
        time.sleep(0.015)
    raise AssertionError(f"Timed out waiting for search seq_id={target_seq}")


def test_find_view_side_by_side_and_strict_mode_isolation(qapp, indexed_container) -> None:
    """Real end-to-end search: All shows separated panels; Documents & Images tabs strictly isolate results."""
    win = SmartVaultWindow(indexed_container)
    try:
        win.navigate_to("find")
        fv = win.find_view

        # 1. All (Side-by-Side) -> Documents left, Visual Images right, never blended
        fv.set_query_and_search("electricity suit", mode="all")
        _wait_for_seq(qapp, fv, fv._seq_id)

        assert not fv._docs_panel.isHidden()
        assert not fv._images_panel.isHidden()
        doc_rows = [f for f in fv._selectable_frames if isinstance(f, _DocResultRow)]
        img_rows = [f for f in fv._selectable_frames if isinstance(f, _ImageResultRow)]
        assert len(doc_rows) >= 1
        assert any("electricity_bill.txt" in r.file_path for r in doc_rows)
        assert len(img_rows) >= 1
        assert any("DSC_002.png" in r.file_path for r in img_rows)

        # 2. Documents tab -> Images panel hidden and zero image queries executed
        fv.set_mode("documents")
        _wait_for_seq(qapp, fv, fv._seq_id)
        assert not fv._docs_panel.isHidden()
        assert fv._images_panel.isHidden()
        assert len(fv._last_bundle.image_results) == 0
        assert len(fv._last_bundle.doc_results) >= 1

        # 3. Images tab + Grid view -> Docs panel hidden and draggable Image Cards rendered
        fv.set_layout_mode("grid")
        fv.set_mode("images")
        _wait_for_seq(qapp, fv, fv._seq_id)
        assert fv._docs_panel.isHidden()
        assert not fv._images_panel.isHidden()
        assert len(fv._last_bundle.doc_results) == 0
        img_cards = [f for f in fv._selectable_frames if isinstance(f, _ImageResultCard)]
        assert len(img_cards) >= 1
    finally:
        win.close()


def test_find_view_draggable_result_emits_real_local_file_drag_mime(
    qapp, indexed_container, monkeypatch
) -> None:
    """Mandatory Drag-OUT test: dragging a rendered result row initiates QDrag with the real local file URL."""
    captured: list[list[Path]] = []

    def _fake_exec(self: QDrag, *_args, **_kwargs):
        mime = self.mimeData()
        assert mime is not None and mime.hasUrls()
        captured.append([Path(u.toLocalFile()).resolve() for u in mime.urls()])
        return Qt.DropAction.CopyAction

    monkeypatch.setattr(QDrag, "exec", _fake_exec)

    win = SmartVaultWindow(indexed_container)
    try:
        win.navigate_to("find")
        fv = win.find_view
        fv.set_query_and_search("medical", mode="documents")
        _wait_for_seq(qapp, fv, fv._seq_id)

        doc_rows = [f for f in fv._selectable_frames if isinstance(f, _DocResultRow)]
        assert len(doc_rows) >= 1
        row = doc_rows[0]

        press = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            QPointF(10, 10),
            QPointF(10, 10),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        move = QMouseEvent(
            QMouseEvent.Type.MouseMove,
            QPointF(60, 10),
            QPointF(60, 10),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        row.mousePressEvent(press)
        row.mouseMoveEvent(move)

        assert len(captured) == 1
        assert captured[0] == [Path(row.file_path).resolve()]
        assert captured[0][0].is_file()
    finally:
        win.close()


def test_find_view_surfaces_search_errors_honestly_in_red_banner(
    qapp, indexed_container, monkeypatch
) -> None:
    """Honest error reporting: search failures must show a visible red error banner with the real message."""

    def _boom(*_args, **_kwargs):
        raise RuntimeError("Corrupt index simulated")

    monkeypatch.setattr(indexed_container.doc_search_engine, "search", _boom)

    win = SmartVaultWindow(indexed_container)
    try:
        win.navigate_to("docs")
        fv = win.find_view
        fv.set_query_and_search("anything", mode="documents")

        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            qapp.processEvents()
            if not fv._banner.isHidden():
                break
            time.sleep(0.015)

        assert not fv._banner.isHidden()
        assert fv._banner.property("error") is True
        assert "Corrupt index simulated" in fv._banner_lbl.text()
    finally:
        win.close()


def test_find_view_discards_search_results_and_errors_after_query_is_cleared(
    qapp, indexed_container
) -> None:
    win = SmartVaultWindow(indexed_container)
    try:
        fv = win.find_view
        fv._search_input.setText("pending query")
        stale_seq = fv._seq_id

        fv.clear_search()
        fv._on_search_finished(
            SearchBundle(
                query="pending query",
                mode="documents",
                seq_id=stale_seq,
                elapsed_ms=1.0,
            )
        )
        fv._on_search_failed(stale_seq, "stale failure")

        assert fv._search_input.text() == ""
        assert fv._last_bundle is None
        assert fv._docs_col_count.text() == "0 matches"
        assert fv._banner.isHidden()
    finally:
        win.close()


def test_sidebar_docs_and_images_modes_and_clean_thread_shutdown(qapp, indexed_container) -> None:
    """Navigating to Docs/Images configures FindView cleanly and closing window stops background QThreads."""
    win = SmartVaultWindow(indexed_container)
    win.navigate_to("docs")
    assert win.find_view._mode == "documents"
    assert win.find_view._layout_mode == "list"

    win.navigate_to("images")
    assert win.find_view._mode == "images"
    assert win.find_view._layout_mode == "grid"

    win.close()
    assert not win.find_view._search_thread.isRunning()
    assert not win.find_view._thumb_thread.isRunning()
