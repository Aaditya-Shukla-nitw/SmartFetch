"""Windows 11 Acrylic frosted-glass backdrop (dwmapi.dll) and native global hotkey (user32.dll)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys
from typing import Callable

# DWM attribute constants (Windows 11 22H2+)
_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWA_SYSTEMBACKDROP_TYPE = 38

_DWMWCP_ROUND = 2
_DWMSBT_TRANSIENTWINDOW = 3  # Windows 11 Acrylic (frosted glass blur of real desktop behind window)

# Win32 Hotkey constants
_WM_HOTKEY = 0x0312
_MOD_CONTROL = 0x0002
_MOD_SHIFT = 0x0004
_MOD_NOREPEAT = 0x4000
_VK_F = 0x46


class _MARGINS(ctypes.Structure):
    _fields_ = [
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    ]


def apply_win11_acrylic(hwnd: int, *, dark_mode: bool = False, rounded: bool = True) -> bool:
    """Enable native Windows 11 Acrylic frosted glass + rounded corners on a Qt window handle."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        dwmapi = ctypes.windll.dwmapi

        # Extend DWM glass frame across the entire frameless client area
        margins = _MARGINS(-1, -1, -1, -1)
        dwmapi.DwmExtendFrameIntoClientArea(wintypes.HWND(hwnd), ctypes.byref(margins))

        # Light vs. dark Acrylic tint
        dark_val = ctypes.c_int(1 if dark_mode else 0)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            ctypes.c_uint(_DWMWA_USE_IMMERSIVE_DARK_MODE),
            ctypes.byref(dark_val),
            ctypes.sizeof(dark_val),
        )

        # Native Windows 11 rounded corners + shadow
        if rounded:
            corner_val = ctypes.c_int(_DWMWCP_ROUND)
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                ctypes.c_uint(_DWMWA_WINDOW_CORNER_PREFERENCE),
                ctypes.byref(corner_val),
                ctypes.sizeof(corner_val),
            )

        # True Acrylic frosted-glass backdrop (blurs desktop & apps behind the window)
        backdrop_val = ctypes.c_int(_DWMSBT_TRANSIENTWINDOW)
        res = dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            ctypes.c_uint(_DWMWA_SYSTEMBACKDROP_TYPE),
            ctypes.byref(backdrop_val),
            ctypes.sizeof(backdrop_val),
        )
        return res == 0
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
