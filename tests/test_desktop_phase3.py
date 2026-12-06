"""Phase 3 automated tests: Embedded PreviewPane (multi-page PDF, Photo, Zoom, Details, OCR Text, Drag-OUT, Errors)."""

from __future__ import annotations

import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QDrag, QMouseEvent
from PySide6.QtWidgets import QApplication

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.core.types import SearchResult
from sfs.desktop.main_window import SmartVaultWindow
from sfs.docs.types import DocSearchResult
from tests.conftest import CountingVisionEmbedder
from tests.test_docs_ocr import MockTextEmbedder


class _StaticOcrBackend:
    is_available = True

    def ocr_image(self, image: Image.Image) -> str:
        return "NCC Medical Examination Form Page Text 2026"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture()
def phase3_container(tmp_path: Path, sample_images_dir: dict[str, Path]):
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    c = SfsContainer(
        settings=settings,
        vision_embedder=CountingVisionEmbedder(),
        text_embedder=MockTextEmbedder(),
        ocr_backend=_StaticOcrBackend(),
    )
    c.pipeline.index_directory(sample_images_dir["root"], recursive=True)

    # Create a real 2-page PDF via Pillow
    docs_dir = tmp_path / "pdfs"
    docs_dir.mkdir()
    pdf_path = docs_dir / "medical_2page.pdf"
    p1 = Image.new("RGB", (400, 520), color=(245, 248, 255))
    p2 = Image.new("RGB", (400, 520), color=(255, 245, 240))
    p1.save(pdf_path, "PDF", save_all=True, append_images=[p2])

    c.doc_pipeline.index_directory(docs_dir, recursive=True)
    yield c, pdf_path, sample_images_dir["sunset"]
    c.close()


def _wait_for_preview_pixmap(qapp: QApplication, pane, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if pane._raw_pixmap is not None and not pane._raw_pixmap.isNull():
            return
        time.sleep(0.015)
    raise AssertionError("Timed out waiting for async preview pixmap render")


def _wait_for_pdf_pages(qapp: QApplication, pane, expected_pages: int, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if len(pane._page_pixmaps) >= expected_pages:
            return
        time.sleep(0.015)
    raise AssertionError(
        f"Timed out waiting for {expected_pages} rendered PDF pages (got {len(pane._page_pixmaps)})"
    )


def test_preview_pane_renders_real_multipage_pdf_stepper_zoom_details_and_text(
    qapp, phase3_container
) -> None:
    container, pdf_path, _ = phase3_container
    hits = container.doc_search_engine.search("medical", limit=5)
    assert len(hits) >= 1
    hit = hits[0]
    assert hit.page_count == 2

    win = SmartVaultWindow(container)
    win.navigate_to("find")
    win.show()
    try:
        pane = win.find_view.preview_pane
        pane.load_item(hit.path, hit)
        _wait_for_pdf_pages(qapp, pane, expected_pages=2)
        qapp.processEvents()

        assert not pane.isHidden()
        assert pane._page_spin.value() == 1
        assert pane._page_total_lbl.text() == "/ 2"
        assert not pane._btn_prev.isEnabled()
        assert pane._btn_next.isEnabled()

        # 1. Page number -> Scroll sync: clicking Next (or changing spinbox) scrolls to page 2
        pane._btn_next.click()
        qapp.processEvents()
        assert pane._page_spin.value() == 2
        assert pane._btn_prev.isEnabled()
        assert not pane._btn_next.isEnabled()
        page2_y = pane._page_labels[2].y()
        assert page2_y > 0
        sb = pane._canvas_scroll.verticalScrollBar()
        expected_y = min(sb.maximum(), max(0, page2_y - 8))
        assert abs(sb.value() - expected_y) <= 12

        # 2. Scroll -> Page number sync: scrolling back to top updates page number to 1
        pane._canvas_scroll.verticalScrollBar().setValue(0)
        qapp.processEvents()
        assert pane._current_page == 1
        assert pane._page_spin.value() == 1

        # Scrolling down to page 2 updates page number to 2 automatically
        pane._canvas_scroll.verticalScrollBar().setValue(page2_y)
        qapp.processEvents()
        assert pane._current_page == 2
        assert pane._page_spin.value() == 2

        # Zoom controls
        pane._btn_zoom_in.click()
        assert pane._zoom_lbl.text() == "125%"
        pane._btn_zoom_out.click()
        assert pane._zoom_lbl.text() == "100%"
        pane._btn_fit.click()
        assert pane._zoom_lbl.text() == "Fit"

        # Details tab
        pane.set_active_tab("details")
        assert pane._det_fields["name"].text() == pdf_path.name
        assert pane._det_fields["type"].text() == "PDF"
        assert "2 page(s)" in pane._det_fields["pages"].text()

        # Text (OCR) tab
        pane.set_active_tab("text")
        assert "NCC Medical Examination Form" in pane._ocr_text_edit.toPlainText()
    finally:
        win.close()


def test_preview_pane_renders_real_photo_and_hides_ocr_tab(qapp, phase3_container) -> None:
    container, _, sunset_path = phase3_container
    item = SearchResult(
        file_id=1,
        path=str(sunset_path),
        filename=sunset_path.name,
        similarity=0.92,
        size_bytes=sunset_path.stat().st_size,
        mtime_ns=sunset_path.stat().st_mtime_ns,
    )

    win = SmartVaultWindow(container)
    try:
        pane = win.find_view.preview_pane
        pane.load_item(item.path, item)
        _wait_for_preview_pixmap(qapp, pane)

        assert pane._tab_text.isHidden()
        assert pane._btn_prev.isHidden()
        assert pane._det_fields["pages"].text() == "Visual Photo Library"
    finally:
        win.close()


def test_preview_pane_surfaces_missing_file_error_honestly(qapp, phase3_container, tmp_path: Path) -> None:
    container, _, _ = phase3_container
    missing = tmp_path / "deleted_report.pdf"
    fake_hit = DocSearchResult(
        file_id=999,
        path=str(missing),
        filename=missing.name,
        doc_type="pdf",
        page_num=1,
        page_count=1,
        ocr_pages=0,
        score=0.8,
        match_kind="keyword",
        snippet="",
        size_bytes=1024,
        mtime_ns=0,
    )

    win = SmartVaultWindow(container)
    try:
        pane = win.find_view.preview_pane
        pane.load_item(fake_hit.path, fake_hit)

        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            qapp.processEvents()
            if not pane._error_lbl.isHidden():
                break
            time.sleep(0.015)

        assert not pane._error_lbl.isHidden()
        assert "File not found on disk" in pane._error_lbl.text()
    finally:
        win.close()


def test_preview_pane_header_drag_out_emits_real_local_file_url(
    qapp, phase3_container, monkeypatch
) -> None:
    container, pdf_path, _ = phase3_container
    captured: list[list[Path]] = []

    def _fake_exec(self: QDrag, *_args, **_kwargs):
        mime = self.mimeData()
        assert mime is not None and mime.hasUrls()
        captured.append([Path(u.toLocalFile()).resolve() for u in mime.urls()])
        return Qt.DropAction.CopyAction

    monkeypatch.setattr(QDrag, "exec", _fake_exec)

    win = SmartVaultWindow(container)
    try:
        hits = container.doc_search_engine.search("medical", limit=5)
        pane = win.find_view.preview_pane
        pane.load_item(hits[0].path, hits[0])

        press = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            QPointF(15, 10),
            QPointF(15, 10),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        move = QMouseEvent(
            QMouseEvent.Type.MouseMove,
            QPointF(75, 10),
            QPointF(75, 10),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        pane._header.mousePressEvent(press)
        pane._header.mouseMoveEvent(move)

        assert len(captured) == 1
        assert captured[0] == [pdf_path.resolve()]
    finally:
        win.close()
        assert not win.find_view.preview_pane._preview_thread.isRunning()


def test_unrelated_low_similarity_ocr_docs_are_filtered_out(phase3_container) -> None:
    """Regression test: unrelated OCR/PDF docs with low vector similarity and no keyword match return 0 results."""
    container, _, _ = phase3_container
    # Only a medical form is indexed; searching for an unrelated query must return 0 hits
    hits = container.doc_search_engine.search("flight ticket boarding pass", limit=10)
    assert hits == []


def test_find_view_stacks_docs_and_images_vertically_when_preview_pane_is_open(
    qapp, phase3_container
) -> None:
    """Regression test: when All + PreviewPane are open together, Docs & Images stack TopToBottom so buttons never clip."""
    from PySide6.QtWidgets import QBoxLayout

    container, _, _ = phase3_container
    hits = container.doc_search_engine.search("medical", limit=5)
    assert len(hits) >= 1

    win = SmartVaultWindow(container)
    try:
        win.navigate_to("find")
        fv = win.find_view
        assert fv._mode == "all"
        # Preview closed -> side-by-side
        assert fv._results_layout.direction() == QBoxLayout.Direction.LeftToRight

        # Select an item -> Preview opens -> Docs & Images stack vertically
        fv._on_item_selected(hits[0].path, hits[0])
        assert not fv.preview_pane.isHidden()
        assert fv._results_layout.direction() == QBoxLayout.Direction.TopToBottom

        # Close Preview -> returns to side-by-side
        fv.preview_pane.close_pane()
        assert fv.preview_pane.isHidden()
        assert fv._results_layout.direction() == QBoxLayout.Direction.LeftToRight
    finally:
        win.close()


def test_narrow_window_never_clips_preview_action_buttons(qapp, phase3_container) -> None:
    """Regression test: at minimum window width (880px), Open/Explorer/Copy buttons keep full label width."""
    container, _, _ = phase3_container
    hits = container.doc_search_engine.search("medical", limit=5)
    assert len(hits) >= 1

    win = SmartVaultWindow(container)
    win.resize(880, 560)
    win.navigate_to("find")
    win.show()
    try:
        pane = win.find_view.preview_pane
        pane.load_item(hits[0].path, hits[0])
        qapp.processEvents()

        for btn in (pane._btn_open, pane._btn_exp, pane._btn_copy):
            text_w = btn.fontMetrics().horizontalAdvance(btn.text())
            assert btn.width() >= text_w + 16
    finally:
        win.close()
