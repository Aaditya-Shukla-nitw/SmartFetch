"""Windows-first platform adapter with POSIX fallback."""

from __future__ import annotations

import ctypes
import os
import stat
from pathlib import Path

from sfs.platform.base import FileIdentity, PlatformAdapter

# Windows file attribute & priority flags
_FILE_ATTRIBUTE_HIDDEN = 0x2
_FILE_ATTRIBUTE_SYSTEM = 0x4
_BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
_INT64_SIGN_BIT = 1 << 63
_UINT64_MOD = 1 << 64


def _to_sqlite_int64(value: int | None) -> int | None:
    """Losslessly map unsigned 64-bit OS IDs (st_dev / st_ino) to signed SQLite INTEGER."""
    if value is None or value == 0:
        return None
    v = int(value) & (_UINT64_MOD - 1)
    if v >= _INT64_SIGN_BIT:
        v -= _UINT64_MOD
    return v


class WindowsPlatformAdapter:
    """Windows NTFS file identity (st_dev, st_ino) and canonical path handling."""

    def normalize_path(self, path: Path | str) -> str:
        resolved = os.path.abspath(os.fspath(path))
        norm = os.path.normpath(resolved)
        # Canonicalize drive letter to uppercase (e.g., 'c:\foo' -> 'C:\foo')
        if len(norm) >= 2 and norm[1] == ":":
            norm = norm[0].upper() + norm[1:]
        return norm

    def get_file_identity(self, path: Path | str) -> FileIdentity:
        st = os.stat(path)
        vol_id = _to_sqlite_int64(st.st_dev)
        file_idx = _to_sqlite_int64(st.st_ino)
        return FileIdentity(
            volume_id=vol_id,
            file_index=file_idx,
            size_bytes=st.st_size,
            mtime_ns=st.st_mtime_ns,
        )

    def is_hidden_or_system(self, path: Path) -> bool:
        if path.name.startswith("."):
            return True
        try:
            st = path.stat()
            attrs = getattr(st, "st_file_attributes", 0)
            return bool(attrs & (_FILE_ATTRIBUTE_HIDDEN | _FILE_ATTRIBUTE_SYSTEM))
        except OSError:
            return False

    def lower_process_priority(self) -> bool:
        try:
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetCurrentProcess()
            return bool(kernel32.SetPriorityClass(handle, _BELOW_NORMAL_PRIORITY_CLASS))
        except Exception:
            return False


class PosixPlatformAdapter:
    """POSIX fallback adapter for macOS / Linux compatibility."""

    def normalize_path(self, path: Path | str) -> str:
        return os.path.normpath(os.path.abspath(os.fspath(path)))

    def get_file_identity(self, path: Path | str) -> FileIdentity:
        st = os.stat(path)
        return FileIdentity(
            volume_id=_to_sqlite_int64(st.st_dev),
            file_index=_to_sqlite_int64(st.st_ino),
            size_bytes=st.st_size,
            mtime_ns=st.st_mtime_ns,
        )

    def is_hidden_or_system(self, path: Path) -> bool:
        if path.name.startswith("."):
            return True
        try:
            mode = path.stat().st_mode
            return not (stat.S_ISREG(mode) or stat.S_ISDIR(mode))
        except OSError:
            return False

    def lower_process_priority(self) -> bool:
        try:
            os.nice(10)
            return True
        except Exception:
            return False


def get_platform_adapter() -> PlatformAdapter:
    if os.name == "nt":
        return WindowsPlatformAdapter()
    return PosixPlatformAdapter()
