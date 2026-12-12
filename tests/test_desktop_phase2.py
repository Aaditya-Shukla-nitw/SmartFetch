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


def test_home_is_single_search_entry_and_workers_stop_on_close(qapp, indexed_container) -> None:
    """Home owns search; document/image filters remain available without duplicate nav entries."""
    win = SmartVaultWindow(indexed_container)
    labels = {button.label() for button, _icon in win._nav_buttons.values()}
    assert "Home" in labels
    assert not labels.intersection({"Find", "Documents", "Images"})

    win.navigate_to("docs")
    assert win.current_page() == "home"
    assert win.find_view._mode == "documents"

    win.navigate_to("images")
    assert win.current_page() == "home"
    assert win.find_view._mode == "images"

    win.close()
    assert not win.find_view._search_thread.isRunning()
    assert not win.find_view._thumb_thread.isRunning()


def test_find_view_explicit_searching_and_failure_clears_previous_results(
    qapp, indexed_container, monkeypatch
) -> None:
    """T006: Submitting a new query clears old results into searching state; failure never leaves stale results."""
    from PySide6.QtWidgets import QLabel

    from sfs.desktop.views.find_view import FindView, _DocResultRow

    fv = FindView(indexed_container)
    try:
        # 1. Run a real query and wait for results
        fv.set_query_and_search("electricity sunset", mode="all")
        deadline = time.monotonic() + 10.0
        while fv._last_bundle is None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.02)
        assert fv._last_bundle is not None
        assert len(fv._docs_inner.findChildren(_DocResultRow)) >= 1
        assert fv._search_state == "results"

        # 2. Submit a different query (hold worker so we can inspect searching state)
        captured: list[tuple] = []
        monkeypatch.setattr(
            fv._search_thread,
            "submit",
            lambda q, mode, seq, limit=10, intent="filename": captured.append((q, mode, seq, limit, intent)),
        )
        fv.set_query_and_search("quarterly audit")
        qapp.processEvents()

        assert fv._search_state == "searching"
        assert fv._docs_inner.findChildren(_DocResultRow) == []
        assert fv._selectable_frames == []
        assert "quarterly audit" in fv._meta_lbl.text()
        doc_texts = " ".join(lbl.text() for lbl in fv._docs_inner.findChildren(QLabel))
        assert "quarterly audit" in doc_texts
        assert fv._docs_col_count.text() == "Searching..."

        # 3. Simulate search failure -> previous results stay cleared, error is visible
        seq_id = captured[-1][2]
        fv._on_search_failed(seq_id, "Simulated index lock error")
        qapp.processEvents()

        assert fv._search_state == "error"
        assert fv._docs_inner.findChildren(_DocResultRow) == []
        assert not fv._banner.isHidden()
        assert "Simulated index lock error" in fv._banner_lbl.text()
        assert fv._docs_col_count.text() == "Search error"
    finally:
        fv.shutdown()
        fv.close()


def test_find_view_keyboard_focus_navigation_and_preview_activation(
    qapp, indexed_container
) -> None:
    """T007: Result rows/cards support keyboard focus, arrow navigation, and Enter/Space preview activation."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent

    from sfs.desktop.views.find_view import FindView

    fv = FindView(indexed_container)
    fv.show()
    try:
        fv.set_query_and_search("electricity sunset", mode="all")
        deadline = time.monotonic() + 10.0
        while fv._last_bundle is None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.02)
        qapp.processEvents()

        assert len(fv._selectable_frames) >= 2
        for frame in fv._selectable_frames:
            assert frame.focusPolicy() == Qt.FocusPolicy.StrongFocus
            assert frame.accessibleName()

        first, second = fv._selectable_frames[0], fv._selectable_frames[1]
        first.setFocus()
        qapp.processEvents()

        # Arrow Down moves focus to next visible result
        down_ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier)
        first.keyPressEvent(down_ev)
        qapp.processEvents()
        assert second.hasFocus() or fv.focusWidget() is second

        # Enter activates selection and opens inline preview for that item
        enter_ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
        second.keyPressEvent(enter_ev)
        qapp.processEvents()
        assert second.property("selected") is True
        assert not fv.preview_pane.isHidden()
        assert fv.preview_pane._current_path == second.file_path

        # Space on first item switches preview to first item
        space_ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
        first.keyPressEvent(space_ev)
        qapp.processEvents()
        assert first.property("selected") is True
        assert second.property("selected") is False
        assert fv.preview_pane._current_path == first.file_path
    finally:
        fv.shutdown()
        fv.close()


def test_find_and_preview_checkable_semantics_and_accessible_icon_controls(
    qapp, indexed_container
) -> None:
    """T008: Mode filters, list/grid toggles, preview tabs use checkable state; icon buttons have Fluent icons + names."""
    from sfs.desktop.views.find_view import FindView

    fv = FindView(indexed_container)
    try:
        # Mode tabs are checkable and mutually synchronized
        assert fv._mode_buttons["all"].isCheckable()
        assert fv._mode_buttons["all"].isChecked() is True
        assert fv._mode_buttons["documents"].isChecked() is False

        fv.set_mode("documents", trigger_search=False)
        assert fv._mode_buttons["documents"].isChecked() is True
        assert fv._mode_buttons["all"].isChecked() is False

        # List/Grid toggles are checkable with accessible names
        assert fv._btn_list.isCheckable() and fv._btn_list.isChecked() is True
        assert fv._btn_grid.isCheckable() and fv._btn_grid.isChecked() is False
        assert fv._btn_list.accessibleName() == "List layout"
        assert fv._btn_grid.accessibleName() == "Grid layout"

        fv.set_layout_mode("grid")
        assert fv._btn_grid.isChecked() is True
        assert fv._btn_list.isChecked() is False

        # PreviewPane tabs are checkable
        pp = fv.preview_pane
        assert pp._tab_preview.isCheckable() and pp._tab_preview.isChecked() is True
        assert pp._tab_details.isCheckable() and pp._tab_details.isChecked() is False
        assert pp._tab_text.isCheckable() and pp._tab_text.isChecked() is False

        pp.set_active_tab("details")
        assert pp._tab_details.isChecked() is True
        assert pp._tab_preview.isChecked() is False

        pp.set_active_tab("text")
        assert pp._tab_text.isChecked() is True
        assert pp._tab_details.isChecked() is False

        # Icon-only preview buttons use Fluent SVG icons (no raw Unicode text) + explicit accessible names
        icon_controls = [
            (pp._btn_close, "Close preview"),
            (pp._btn_prev, "Previous page"),
            (pp._btn_next, "Next page"),
            (pp._btn_zoom_out, "Zoom out"),
            (pp._btn_zoom_in, "Zoom in"),
        ]
        for btn, expected_name in icon_controls:
            assert btn.text() == ""
            assert not btn.icon().isNull()
            assert btn.accessibleName() == expected_name
    finally:
        fv.shutdown()
        fv.close()


def test_find_empty_states_and_responsive_image_grid_never_overflow(
    qapp, indexed_container
) -> None:
    """Empty Find tabs use balanced EmptyState cards; Image Grid fits cleanly inside its pane."""
    from sfs.desktop.design import EmptyState
    from sfs.desktop.views.find_view import FindView, _ImageResultCard

    fv = FindView(indexed_container)
    fv.resize(880, 560)
    fv.show()
    try:
        qapp.processEvents()
        # 1. Idle Find state renders EmptyState cards with symmetric scroll margins
        doc_empties = fv._docs_inner.findChildren(EmptyState)
        img_empties = fv._images_inner.findChildren(EmptyState)
        assert len(doc_empties) == 1
        assert len(img_empties) == 1
        dm = fv._docs_list_lay.contentsMargins()
        im = fv._images_container_lay.contentsMargins()
        assert dm.left() == dm.right() and dm.left() >= 6
        assert im.left() == im.right() and im.left() >= 6

        # 2. Image Grid fits inside _images_scroll viewport without horizontal overflow
        fv.set_mode("images", trigger_search=False)
        fv.set_layout_mode("grid")
        fv.set_query_and_search("sunset", mode="images")
        deadline = time.monotonic() + 10.0
        while fv._last_bundle is None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.02)
        qapp.processEvents()

        cards = fv._images_inner.findChildren(_ImageResultCard)
        assert len(cards) >= 1
        vp_w = fv._images_scroll.viewport().width()
        for card in cards:
            right_edge = card.mapTo(fv._images_scroll.viewport(), card.rect().bottomRight()).x()
            assert right_edge <= vp_w + 2, f"Card overflows image pane: {right_edge} > {vp_w}"
    finally:
        fv.shutdown()
        fv.close()
