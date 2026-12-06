"""Windows 11 Acrylic frosted-glass backdrop (SetWindowCompositionAttribute) and global hotkey."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys
from typing import Callable

# DWM rounded corner constants (Windows 11)
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWCP_ROUND = 2

# SetWindowCompositionAttribute constants (works with frameless Qt WA_TranslucentBackground!)
_WCA_ACCENT_POLICY = 19
_ACCENT_ENABLE_BLURBEHIND = 3
_ACCENT_ENABLE_ACRYLICBLURBEHIND = 4

# Win32 Hotkey constants
_WM_HOTKEY = 0x0312
_MOD_CONTROL = 0x0002
_MOD_SHIFT = 0x0004
_MOD_NOREPEAT = 0x4000
_VK_F = 0x46


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_uint),
        ("AccentFlags", ctypes.c_uint),
        ("GradientColor", ctypes.c_uint),  # 0xAABBGGRR
        ("AnimationId", ctypes.c_uint),
    ]


class _WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(_ACCENT_POLICY)),
        ("SizeOfData", ctypes.c_size_t),
    ]


def apply_win11_acrylic(
    hwnd: int,
    *,
    dark_mode: bool = False,
    rounded: bool = True,
    tint_aabbggrr: int | None = None,
) -> bool:
    """Apply real Windows 11 frosted-glass Acrylic blur + rounded corners to a frameless Qt HWND."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        # 1. Native Windows 11 rounded corners + drop shadow
        if rounded:
            dwmapi = ctypes.windll.dwmapi
            corner_val = ctypes.c_int(_DWMWCP_ROUND)
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                ctypes.c_uint(_DWMWA_WINDOW_CORNER_PREFERENCE),
                ctypes.byref(corner_val),
                ctypes.sizeof(corner_val),
            )

        # 2. True frosted-glass Acrylic blur behind frameless WA_TranslucentBackground window
        user32 = ctypes.windll.user32
        set_wca = user32.SetWindowCompositionAttribute
        set_wca.argtypes = [wintypes.HWND, ctypes.POINTER(_WINDOWCOMPOSITIONATTRIBDATA)]
        set_wca.restype = ctypes.c_int

        # Soft milky lavender-white tint (alpha ~0x66 = 40% so blurred desktop shines through clearly)
        if tint_aabbggrr is None:
            tint_aabbggrr = 0x66221C2A if dark_mode else 0x66FFF8FA

        accent = _ACCENT_POLICY()
        accent.AccentState = _ACCENT_ENABLE_ACRYLICBLURBEHIND
        accent.AccentFlags = 2  # Draw all borders cleanly
        accent.GradientColor = tint_aabbggrr
        accent.AnimationId = 0

        data = _WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = _WCA_ACCENT_POLICY
        data.Data = ctypes.pointer(accent)
        data.SizeOfData = ctypes.sizeof(accent)

        res = set_wca(wintypes.HWND(hwnd), ctypes.byref(data))
        if not res:
            # Fallback to classic BlurBehind if Acrylic is unsupported on older Windows builds
            accent.AccentState = _ACCENT_ENABLE_BLURBEHIND
            res = set_wca(wintypes.HWND(hwnd), ctypes.byref(data))
        return bool(res)
    except Exception:
        return False


def create_global_hotkey_filter(
    on_trigger: Callable[[], None],
    *,
    hotkey_id: int = 0x5F5F,
    modifiers: int = _MOD_CONTROL | _MOD_SHIFT | _MOD_NOREPEAT,
    vk: int = _VK_F,
):
    """Create and register a zero-polling Win32 global hotkey (default: Ctrl + Shift + F)."""
    from PySide6.QtCore import QAbstractNativeEventFilter

    class _WinHotkeyFilter(QAbstractNativeEventFilter):
        def __init__(self) -> None:
            super().__init__()
            self._registered = False
            if sys.platform == "win32":
                try:
                    ok = ctypes.windll.user32.RegisterHotKey(None, hotkey_id, modifiers, vk)
                    self._registered = bool(ok)
                except Exception:
                    self._registered = False

        @property
        def is_registered(self) -> bool:
            return self._registered

        def unregister(self) -> None:
            if self._registered and sys.platform == "win32":
                try:
                    ctypes.windll.user32.UnregisterHotKey(None, hotkey_id)
                except Exception:
                    pass
                self._registered = False

        def nativeEventFilter(self, event_type, message):  # type: ignore[override]
            if sys.platform == "win32" and event_type == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == _WM_HOTKEY and msg.wParam == hotkey_id:
                    on_trigger()
                    return True, 0
            return False, 0

    return _WinHotkeyFilter()
