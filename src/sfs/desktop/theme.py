"""Backward-compatible theme facade backed by the centralized SmartVault design system."""

from __future__ import annotations

from PySide6.QtGui import QIcon

from sfs.desktop.design import (
    COLORS,
    build_stylesheet,
    fluent_icon,
    make_app_icon,
    make_folder_icon,
)

# Token-backed colour constants (kept for existing imports while screens migrate in Phases 2-3)
COLOR_BG = COLORS.bg
COLOR_SIDEBAR = COLORS.sidebar
COLOR_SURFACE = COLORS.surface
COLOR_HOVER = COLORS.hover
COLOR_BORDER = COLORS.border
COLOR_BORDER_STRONG = COLORS.border_strong
COLOR_TEXT = COLORS.text_primary
COLOR_TEXT_SECONDARY = COLORS.text_body_muted
COLOR_TEXT_MUTED = COLORS.text_secondary
COLOR_ACCENT = COLORS.primary
COLOR_ACCENT_HOVER = COLORS.primary_hover
COLOR_ACCENT_SOFT = COLORS.primary_soft
COLOR_ACCENT_BORDER = COLORS.primary_border

MAIN_WINDOW_QSS = build_stylesheet()


def make_glyph_icon(kind: str, color: str = COLOR_TEXT_SECONDARY, size: int = 18) -> QIcon:
    """Render a crisp Fluent UI System Icon (delegating to sfs.desktop.design.icons)."""
    return fluent_icon(kind, color=color, size=size)


__all__ = [
    "COLOR_ACCENT",
    "COLOR_ACCENT_BORDER",
    "COLOR_ACCENT_HOVER",
    "COLOR_ACCENT_SOFT",
    "COLOR_BG",
    "COLOR_BORDER",
    "COLOR_BORDER_STRONG",
    "COLOR_HOVER",
    "COLOR_SIDEBAR",
    "COLOR_SURFACE",
    "COLOR_TEXT",
    "COLOR_TEXT_MUTED",
    "COLOR_TEXT_SECONDARY",
    "MAIN_WINDOW_QSS",
    "make_app_icon",
    "make_folder_icon",
    "make_glyph_icon",
]
