"""Automated UI geometry guardrails: catch clipped widgets, squashed buttons, and overlapping siblings."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QApplication,
    QCheckBox,
    QScrollArea,
    QScrollBar,
    QSpinBox,
    QStackedWidget,
    QWidget,
)

from scripts.capture_ui_snapshots import SCREENS, SIZES, seed_stress_workspace
from sfs.desktop.main_window import SmartVaultWindow


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _pump(app: QApplication, duration: float = 0.06) -> None:
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


def _wait_until(app: QApplication, predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.015)


def _inside_scroll_viewport(widget: QWidget) -> bool:
    """Return True if widget lives inside a scrollable viewport (may legitimately extend past scroll rect)."""
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, (QScrollArea, QAbstractScrollArea)):
            return True
        parent = parent.parentWidget()
    return False


def _widget_label(w: QWidget) -> str:
    name = w.objectName() or w.accessibleName() or getattr(w, "text", lambda: "")()
    if callable(name):
        name = ""
    short = str(name).strip().replace("\n", " ")[:32]
    return f"{type(w).__name__}({short!r})"


def _collect_geometry_issues(win: SmartVaultWindow) -> list[str]:
    issues: list[str] = []
    win_rect = QRect(0, 0, win.width(), win.height())
    tolerance = 2

    # 1. Check squashed buttons & widgets clipped outside the window
    for w in win.findChildren(QWidget):
        if not w.isVisible() or w.width() == 0 or w.height() == 0:
            continue
        if isinstance(w, (QScrollBar,)):
            continue
        # Skip internal subcontrols (e.g. QLineEdit clear button, QSpinBox up/down arrows)
        if isinstance(w.parentWidget(), QSpinBox):
            continue

        if isinstance(w, QAbstractButton) and not isinstance(w, QCheckBox):
            if w.objectName() == "qt_lineedit_clear_button" or w.parentWidget() and w.parentWidget().metaObject().className() == "QLineEdit":
                continue
            if w.width() < 24 or w.height() < 24:
                issues.append(f"Squashed button {_widget_label(w)}: {w.width()}x{w.height()} (<24px)")

        if not _inside_scroll_viewport(w):
            top_left = w.mapTo(win, QPoint(0, 0))
            rect = QRect(top_left, w.size())
            if (
                rect.left() < win_rect.left() - tolerance
                or rect.top() < win_rect.top() - tolerance
                or rect.right() > win_rect.right() + tolerance
                or rect.bottom() > win_rect.bottom() + tolerance
            ):
                issues.append(
                    f"Clipped widget {_widget_label(w)} rect=({rect.left()},{rect.top()},{rect.width()}x{rect.height()}) "
                    f"outside window {win.width()}x{win.height()}"
                )

    # 2. Check overlapping visible sibling widgets inside layout-managed containers
    for parent in [win, *win.findChildren(QWidget)]:
        if not parent.isVisible() or parent.layout() is None:
            continue
        if isinstance(parent, (QStackedWidget, QScrollArea, QAbstractScrollArea)):
            continue
        children = [
            c
            for c in parent.children()
            if isinstance(c, QWidget)
            and c.isVisible()
            and c.width() > 0
            and c.height() > 0
            and not isinstance(c, QScrollBar)
            and not c.isWindow()
        ]
        for i in range(len(children)):
            r1 = children[i].geometry()
            for j in range(i + 1, len(children)):
                r2 = children[j].geometry()
                inter = r1.intersected(r2)
                if not inter.isEmpty() and inter.width() > 4 and inter.height() > 4:
                    issues.append(
                        f"Overlapping siblings in {_widget_label(parent)}: "
                        f"{_widget_label(children[i])} {r1.getRect()} vs "
                        f"{_widget_label(children[j])} {r2.getRect()} (overlap {inter.width()}x{inter.height()})"
                    )

    return issues


@pytest.mark.parametrize("width,height", SIZES)
def test_all_screens_have_no_clipped_squashed_or_overlapping_widgets(
    qapp: QApplication, tmp_path: Path, width: int, height: int
) -> None:
    container, _pdf_path = seed_stress_workspace(tmp_path)
    win = SmartVaultWindow(container)
    win.set_engine_ready(True)
    win.refresh_counts()
    win.show()
    old = win.size()
    win.resize(width, height)
    win.resizeEvent(QResizeEvent(QSize(width, height), old))
    _pump(qapp, 0.08)

    try:
        doc_hits = container.doc_search_engine.search("architecture", limit=5)
        first_doc_hit = doc_hits[0] if doc_hits else None
        failures: list[str] = []

        for screen in SCREENS:
            win.clear_feedback()
            if screen == "home":
                win.find_view.preview_pane.hide()
                win.navigate_to("home")
            elif screen == "folders":
                win.navigate_to("folders")
                win.notify("Index synchronization failed: test banner.", tone="error")
            elif screen == "find":
                win.find_view.preview_pane.hide()
                win.navigate_to("find")
                win.find_view.set_query_and_search("architecture", mode="all")
                _wait_until(
                    qapp,
                    lambda: (
                        win.find_view._last_bundle is not None
                        and len(win.find_view._last_bundle.doc_results) > 0
                        and len(win.find_view._last_bundle.image_results) > 0
                    ),
                )
            elif screen == "docs":
                win.find_view.preview_pane.hide()
                win.navigate_to("docs")
                win.find_view.set_query_and_search("architecture", mode="documents")
                _wait_until(
                    qapp,
                    lambda: (
                        win.find_view._last_bundle is not None
                        and win.find_view._last_bundle.mode == "documents"
                        and len(win.find_view._last_bundle.doc_results) > 0
                    ),
                )
            elif screen == "images":
                win.find_view.preview_pane.hide()
                win.navigate_to("images")
                win.find_view.set_query_and_search("architecture", mode="images")
                _wait_until(
                    qapp,
                    lambda: (
                        win.find_view._last_bundle is not None
                        and win.find_view._last_bundle.mode == "images"
                        and len(win.find_view._last_bundle.image_results) > 0
                    ),
                )
            elif screen == "preview":
                win.navigate_to("find")
                win.find_view.set_query_and_search("architecture", mode="all")
                _wait_until(
                    qapp,
                    lambda: (
                        win.find_view._last_bundle is not None
                        and len(win.find_view._last_bundle.doc_results) > 0
                    ),
                )
                if first_doc_hit is not None:
                    pane = win.find_view.preview_pane
                    pane.load_item(first_doc_hit.path, first_doc_hit)
                    _wait_until(qapp, lambda: len(pane._page_pixmaps) >= 1)

            _pump(qapp, 0.08)
            screen_issues = _collect_geometry_issues(win)
            for issue in screen_issues:
                failures.append(f"[{screen} @ {width}x{height}] {issue}")

        assert not failures, "UI geometry issues found:\n" + "\n".join(failures)
    finally:
        win.close()
        _pump(qapp, 0.05)
        container.close()
