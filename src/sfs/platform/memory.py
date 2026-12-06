"""Cross-platform process memory release & RSS inspection helpers (Windows working-set trim)."""

from __future__ import annotations

import gc
import logging
import sys

logger = logging.getLogger(__name__)


def _trim_windows_working_set() -> bool:
    """Ask Windows to reclaim unused pages from this process's working set."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        handle = kernel32.GetCurrentProcess()
        # Try K32EmptyWorkingSet first (standard on Windows 7/10/11)
        empty_ws = getattr(kernel32, "K32EmptyWorkingSet", None)
        if empty_ws is not None:
            empty_ws.argtypes = [ctypes.c_void_p]
            empty_ws.restype = ctypes.c_int
            if empty_ws(handle):
                return True

        # Fallback: SetProcessWorkingSetSize(handle, -1, -1)
        set_ws = kernel32.SetProcessWorkingSetSize
        set_ws.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t]
        set_ws.restype = ctypes.c_int
        max_size_t = ctypes.c_size_t(-1).value
        return bool(set_ws(handle, max_size_t, max_size_t))
    except Exception:
        logger.debug("Windows working-set trim failed", exc_info=True)
        return False


def release_unused_memory(*, trim_working_set: bool = True) -> bool:
    """Run Python GC and (on Windows) trim unused native heap pages back to the OS.

    Safe to call after unloading ONNX sessions or finishing a heavy indexing/preview pass.
    Returns True if the OS working-set trim succeeded.
    """
    gc.collect()
    if trim_working_set:
        return _trim_windows_working_set()
    return False


def get_process_rss_mb() -> float:
    """Return current process working-set (RSS) memory in MiB, or 0.0 if unavailable."""
    if sys.platform != "win32":
        return 0.0
    try:
        import ctypes
        from ctypes import wintypes

        class _ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        get_mem = getattr(kernel32, "K32GetProcessMemoryInfo", None)
        if get_mem is None:
            get_mem = ctypes.windll.psapi.GetProcessMemoryInfo
        get_mem.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
        get_mem.restype = ctypes.c_int
        counters = _ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        ok = get_mem(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        if ok:
            return counters.WorkingSetSize / (1024.0 * 1024.0)
    except Exception:
        logger.debug("Could not query Windows process memory info", exc_info=True)
    return 0.0
