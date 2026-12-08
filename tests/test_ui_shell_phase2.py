"""Phase 2 UI redesign tests: shared application shell, navigation, responsive sidebar, and app-wide feedback."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QApplication

from sfs.__version__ import APP_NAME
from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.design import StatusBadge
from sfs.desktop.main_window import (
    COMPACT_BREAKPOINT,
    SIDEBAR_COMPACT_WIDTH,
    SIDEBAR_WIDTH,
    SmartVaultWindow,
)
from tests.conftest import CountingVisionEmbedder
from tests.test_docs_ocr import MockTextEmbedder


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(qapp, tmp_path: Path):
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    c = SfsContainer(
        settings=settings,
        vision_embedder=CountingVisionEmbedder(),
        text_embedder=MockTextEmbedder(),
    )
    w = SmartVaultWindow(c)
    yield w
    w.close()
    c.close()


def _resize(w: SmartVaultWindow, width: int, height: int = 700) -> None:
    old = w.size()
    w.resize(width, height)
    w.resizeEvent(QResizeEvent(QSize(width, height), old))


def test_sidebar_uses_grouped_fluent_nav_items_without_emojis(win) -> None:
    labels = [btn.label() for btn, _ in win._nav_buttons.values()]
    assert labels == ["Home", "Find", "Documents", "Images", "Collections", "Folder Watch", "Organize"]
    # No emoji / pictograph characters anywhere in navigation labels or page titles
    for text in labels + [win._crumb_lbl.text()]:
        assert all(ord(ch) < 0x2190 or ch in "—•›" for ch in text), text
    groups = [lbl.text() for lbl in win._nav_group_labels]
    assert groups == ["LIBRARY", "MANAGE"]
    for btn, _ in win._nav_buttons.values():
        assert not btn.icon().isNull()
        assert btn.accessibleName().endswith("page")


def test_active_nav_state_and_window_title_follow_navigation(win) -> None:
    win.navigate_to("folders")
    assert win.current_page() == "folders"
    assert win._nav_buttons["folders"][0].is_active()
    assert win._nav_buttons["folders"][0].accessibleDescription() == "Current page"
    assert not win._nav_buttons["home"][0].is_active()
    assert win.windowTitle() == f"Folder Watch — {APP_NAME}"
    win.go_back()
    assert win._nav_buttons["home"][0].is_active()
    assert win.windowTitle() == f"Home — {APP_NAME}"


def test_back_forward_are_accessible_icon_buttons(win) -> None:
    assert win._btn_back.accessibleName() == "Back"
    assert win._btn_fwd.accessibleName() == "Forward"
    assert "Alt+Left" in win._btn_back.toolTip()
    assert not win._btn_back.icon().isNull()
    assert win._btn_back.text() == ""


def test_sidebar_collapses_to_icon_rail_on_narrow_window_and_restores(win) -> None:
    _resize(win, COMPACT_BREAKPOINT + 200)
    assert not win.is_sidebar_compact()
    assert win._sidebar.width() == SIDEBAR_WIDTH
    assert win._nav_buttons["docs"][0].text().strip() == "Documents"

    _resize(win, COMPACT_BREAKPOINT - 100)
    assert win.is_sidebar_compact()
    assert win._sidebar.width() == SIDEBAR_COMPACT_WIDTH
    docs_btn = win._nav_buttons["docs"][0]
    assert docs_btn.text() == ""
    assert docs_btn.toolTip() == "Documents"
    assert docs_btn.accessibleName() == "Documents page"
    assert win._meter.isHidden()
    assert all(lbl.isHidden() for lbl in win._nav_group_labels)

    _resize(win, COMPACT_BREAKPOINT + 200)
    assert not win.is_sidebar_compact()
    assert docs_btn.text().strip() == "Documents"
    assert not win._meter.isHidden()


def test_window_minimum_size_and_initial_size_fit_screen(win) -> None:
    assert win.minimumWidth() == 880
    assert win.minimumHeight() == 560
    assert win.width() >= 880 and win.height() >= 560


def test_status_badge_is_meaningful_with_icon_text_and_library_tooltip(win) -> None:
    assert isinstance(win._status_pill, StatusBadge)
    win.set_engine_ready(True)
    assert win._status_pill.text() == "Ready"
    assert "Search is ready" in win._status_pill.toolTip()
    assert "0 photos and 0 documents indexed" in win._status_pill.toolTip()

    win._on_busy_changed(True, "Indexing Photos...")
    assert win._status_pill.state() == "busy"
    assert win._status_pill.text() == "Indexing Photos..."
    assert "Indexing Photos..." in win._status_pill.toolTip()

    win._on_busy_changed(False, "Ready")
    assert win._status_pill.state() == "ready"


def test_engine_error_is_sticky_through_busy_transitions(win) -> None:
    """Regression: a finished background job must not silently overwrite an engine error with Ready."""
    win.set_engine_error("Model startup error — missing weights")
    assert win._status_pill.state() == "error"
    win._on_busy_changed(True, "Indexing Docs...")
    win._on_busy_changed(False, "Ready")
    assert win._status_pill.state() == "error"
    assert win._status_pill.text() == "Error"
    assert "missing weights" in win._status_pill.toolTip()
    # Error feedback banner stays visible (no auto-hide) until dismissed
    assert not win._feedback_host.isHidden()
    assert win.feedback_banner.tone() == "error"
    assert not win._feedback_timer.isActive()


def test_app_wide_feedback_auto_hides_and_can_be_dismissed(win, qapp) -> None:
    win.notify("Search completed.", tone="success", timeout_ms=10)
    assert not win._feedback_host.isHidden()
    assert win.feedback_banner.message() == "Search completed."
    assert win._feedback_timer.isActive()
    win._feedback_timer.timeout.emit()
    assert win._feedback_host.isHidden()

    win.notify("File could not be opened.", tone="warning")
    win.feedback_banner._on_dismiss()
    assert win._feedback_host.isHidden()


def test_folders_dropped_on_home_shows_success_feedback(win, tmp_path: Path) -> None:
    calls: list[tuple[list[str], str]] = []
    win.folders_view.enqueue_folders = lambda folders, kind: calls.append((folders, kind))  # type: ignore[assignment]
    f1 = tmp_path / "A"
    f2 = tmp_path / "B"
    f1.mkdir()
    f2.mkdir()
    win._on_folders_dropped_on_home([str(f1), str(f2)])
    assert calls == [([str(f1), str(f2)], "both")]
    assert win.current_page() == "folders"
    assert win.feedback_banner.tone() == "success"
    assert "Added 2 folders to Folder Watch" in win.feedback_banner.message()
