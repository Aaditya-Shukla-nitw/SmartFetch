"""Tests for Phase 1 SmartVault Design System Foundation (tokens, WCAG contrast, Fluent icons, components)."""

from __future__ import annotations

import os

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from sfs.desktop.design import (
    COLORS,
    DIMS,
    RADIUS,
    SPACE,
    TYPOGRAPHY,
    Card,
    ConfirmDialog,
    DestructiveButton,
    EmptyState,
    FeedbackBanner,
    IconButton,
    LoadingIndicator,
    NavItemButton,
    PrimaryButton,
    SearchInput,
    SecondaryButton,
    StatusBadge,
    available_icon_names,
    build_stylesheet,
    contrast_ratio,
    fluent_icon,
    fluent_pixmap,
    make_app_icon,
    make_folder_icon,
)


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    return app


def test_design_tokens_match_specification():
    assert COLORS.primary == "#2563EB"
    assert COLORS.bg == "#F8FAFC"
    assert COLORS.surface == "#FFFFFF"
    assert COLORS.text_primary == "#111827"
    assert COLORS.text_secondary == "#64748B"
    assert COLORS.border == "#E2E8F0"
    assert COLORS.success == "#15803D"
    assert COLORS.warning == "#B45309"
    assert COLORS.error == "#DC2626"

    # 4 px base spacing scale
    for val in (SPACE.xs, SPACE.sm, SPACE.md, SPACE.lg, SPACE.xl, SPACE.xxl, SPACE.xxxl):
        assert val % 4 == 0

    # Typography hierarchy
    assert "Segoe UI Variable" in TYPOGRAPHY.font_stack
    assert 28 <= TYPOGRAPHY.page_title.size_px <= 32
    assert 18 <= TYPOGRAPHY.section_heading.size_px <= 20
    assert 15 <= TYPOGRAPHY.card_heading.size_px <= 16
    assert 14 <= TYPOGRAPHY.body.size_px <= 15
    assert 12 <= TYPOGRAPHY.supporting.size_px <= 13
    assert TYPOGRAPHY.button.size_px == 14

    # Recommended component dimensions
    assert 36 <= DIMS.button_height <= 40
    assert 40 <= DIMS.search_height <= 44
    assert 10 <= RADIUS.card <= 12


def test_wcag_aa_contrast_ratios():
    # Primary & secondary text on surface and background must meet >= 4.5:1
    assert contrast_ratio(COLORS.text_primary, COLORS.surface) >= 4.5
    assert contrast_ratio(COLORS.text_primary, COLORS.bg) >= 4.5
    assert contrast_ratio(COLORS.text_secondary, COLORS.surface) >= 4.5
    assert contrast_ratio(COLORS.text_secondary, COLORS.bg) >= 4.5

    # Primary button text & interactive links
    assert contrast_ratio(COLORS.text_on_primary, COLORS.primary) >= 4.5
    assert contrast_ratio(COLORS.primary, COLORS.surface) >= 4.5
    assert contrast_ratio(COLORS.primary, COLORS.primary_soft) >= 4.5

    # Semantic status text on soft surfaces
    assert contrast_ratio(COLORS.success, COLORS.success_soft) >= 4.5
    assert contrast_ratio(COLORS.warning, COLORS.warning_soft) >= 4.5
    assert contrast_ratio(COLORS.error_text, COLORS.error_soft) >= 4.5


def test_fluent_svg_icon_catalog_renders_and_caches(qapp):
    names = available_icon_names()
    assert len(names) >= 20
    for name in names:
        pix = fluent_pixmap(name, color=COLORS.text_primary, size=DIMS.icon_sidebar)
        assert not pix.isNull(), f"Icon {name} rendered null pixmap"
        assert pix.devicePixelRatio() == 2.0
        icon = fluent_icon(name, color=COLORS.primary, size=DIMS.icon_button)
        assert not icon.isNull(), f"Icon {name} rendered null QIcon"

    # Aliases & brand icons
    for alias in ("find", "docs", "images", "folders", "back", "forward"):
        assert not fluent_icon(alias).isNull()
    assert not make_app_icon().isNull()
    assert not make_folder_icon(32).isNull()

    # Cache hit returns identical object
    p1 = fluent_pixmap("search", color=COLORS.primary, size=20)
    p2 = fluent_pixmap("search", color=COLORS.primary, size=20)
    assert p1 is p2


def test_reusable_components_accessibility_and_states(qapp):
    # Buttons: height, focus policy, accessible name, loading state
    primary = PrimaryButton("Add Folder", icon_name="folder_add")
    assert primary.minimumHeight() >= 36
    assert primary.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert primary.accessibleName() == "Add Folder"
    primary.set_loading(True, "Adding...")
    assert not primary.isEnabled()
    assert primary.text() == "Adding..."
    primary.set_loading(False)
    assert primary.isEnabled()
    assert primary.text() == "Add Folder"

    secondary = SecondaryButton("Refresh", icon_name="refresh")
    assert secondary.property("class") == "secondaryBtn"
    destructive = DestructiveButton("Remove", icon_name="delete")
    assert destructive.property("class") == "dangerBtn"

    icon_btn = IconButton("arrow_left", "Go back")
    assert icon_btn.accessibleName() == "Go back"
    assert icon_btn.toolTip() == "Go back"

    # SearchInput
    search = SearchInput("Search documents and photos...")
    assert search.minimumHeight() >= 40
    assert search.isClearButtonEnabled()
    assert search.accessibleName() == "Search"

    # Card
    card = Card()
    assert card.property("class") == "panelCard"

    # NavItemButton
    nav = NavItemButton("Folder Watch", "folder_watch")
    assert nav.minimumHeight() == DIMS.nav_item_height
    assert nav.property("active") == "false"
    nav.set_active(True)
    assert nav.property("active") == "true"

    # StatusBadge (icon + text)
    badge = StatusBadge("Ready", state="ready")
    assert badge.text() == "Ready"
    assert "Ready" in badge.accessibleName()
    badge.set_status("busy", "Indexing 12 files...")
    assert badge.state() == "busy"
    assert badge.text() == "Indexing 12 files..."

    # FeedbackBanner
    banner = FeedbackBanner()
    assert not banner.isVisible()
    dismissed_events = []
    banner.dismissed.connect(lambda: dismissed_events.append(True))
    banner.show_message("Folder added successfully.", tone="success")
    assert banner.tone() == "success"
    assert banner.message() == "Folder added successfully."
    assert "Success" in banner.accessibleName()
    banner._on_dismiss()
    assert len(dismissed_events) == 1
    assert banner.message() == ""

    # EmptyState
    empty = EmptyState(
        "collections",
        "No collections yet",
        "Collections will let you group related documents and photos.",
        action_text="Explore Find",
    )
    clicked = []
    empty.action_clicked.connect(lambda: clicked.append(True))
    assert empty.action_button is not None
    empty.action_button.click()
    assert len(clicked) == 1

    # LoadingIndicator
    loader = LoadingIndicator("Syncing folders...")
    assert loader.text() == "Syncing folders..."
    loader.set_progress(5, 10, "Indexing 5 / 10")
    assert loader.text() == "Indexing 5 / 10"

    # ConfirmDialog
    dlg = ConfirmDialog(
        "Remove folder?",
        "This removes the folder from SmartVault's index without deleting files on disk.",
        confirm_text="Remove Folder",
        destructive=True,
    )
    assert dlg.windowTitle() == "Remove folder?"
    assert dlg.accessibleName() == "Remove folder?"
    assert dlg.confirm_btn.property("class") == "dangerBtn"


def test_stylesheet_has_focus_states_and_no_purple():
    qss = build_stylesheet()
    assert ":focus" in qss
    assert "#2563EB" in qss
    assert "#F8FAFC" in qss
    assert "Segoe UI Variable" in qss
    # No purple hex accents
    for forbidden in ("#7C3AED", "#8B5CF6", "#9333EA", "#A855F7", "#6D28D9"):
        assert forbidden.lower() not in qss.lower()
