"""Read-only Windows Virtual Semantic Drive driver backed by WinFsp (`winfspy`)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import threading
import time
from typing import TYPE_CHECKING, Any

from sfs.vfs.resolver import SemanticTreeResolver, VirtualEntry

if TYPE_CHECKING:
    from sfs.container import SfsContainer

# Windows FILETIME epoch offset (100-nanosecond intervals between 1601-01-01 and 1970-01-01)
_EPOCH_DIFF_100NS = 116444736000000000


def _ns_to_filetime(ts_ns: int) -> int:
    if not ts_ns:
        ts_ns = time.time_ns()
    return (ts_ns // 100) + _EPOCH_DIFF_100NS


def check_winfsp_available() -> tuple[bool, str]:
    """Verify both the Windows WinFsp driver DLL and Python `winfspy` package are installed."""
    dll_paths = [
        Path(r"C:\Program Files (x86)\WinFsp\bin\winfsp-x64.dll"),
        Path(r"C:\Program Files\WinFsp\bin\winfsp-x64.dll"),
    ]
    if not any(p.is_file() for p in dll_paths):
        return (
            False,
            "WinFsp driver is not installed. Install it via:\n"
            "  winget install WinFsp.WinFsp\n"
            "or download from https://winfsp.dev/rel/",
        )
    try:
        import winfspy  # noqa: F401
    except ImportError:
        return (
            False,
            "Python package `winfspy` is not installed. Install it via:\n"
            "  uv pip install --python .\\.venv\\Scripts\\python.exe winfspy",
        )
    return (True, "ok")


def _build_filesystem(
    container: SfsContainer,
    mountpoint: str = "S:",
    volume_label: str = "NextGenFS",
):
    ok, msg = check_winfsp_available()
    if not ok:
        raise RuntimeError(msg)

    from winfspy import (
        BaseFileSystemOperations,
        FILE_ATTRIBUTE,
        FileSystem,
        NTStatusAccessDenied,
        NTStatusEndOfFile,
        NTStatusObjectNameNotFound,
        operation,
    )

    resolver = SemanticTreeResolver(
        vfolder_repo=container.vfolder_repo,
        search_engine=container.search_engine,
    )

    @dataclass
    class _OpenContext:
        virtual_path: str
        entry: VirtualEntry

    def _entry_to_info(entry: VirtualEntry) -> dict:
        ft = _ns_to_filetime(entry.mtime_ns)
        if entry.is_dir:
            attrs = FILE_ATTRIBUTE.FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE.FILE_ATTRIBUTE_READONLY
            size = 0
        else:
            attrs = FILE_ATTRIBUTE.FILE_ATTRIBUTE_NORMAL | FILE_ATTRIBUTE.FILE_ATTRIBUTE_READONLY
            size = entry.size_bytes
        return {
            "file_attributes": attrs,
            "allocation_size": ((size + 4095) // 4096) * 4096 if size else 0,
            "file_size": size,
            "creation_time": ft,
            "last_access_time": ft,
            "last_write_time": ft,
            "change_time": ft,
            "index_number": abs(hash(entry.real_path or entry.name)) & ((1 << 63) - 1),
        }

    class _SemanticFS(BaseFileSystemOperations):
        @operation
        def get_volume_info(self):
            return {
                "total_size": 1024 * 1024 * 1024 * 100,
                "free_size": 0,
                "volume_label": volume_label,
            }

        @operation
        def get_security_by_name(self, file_name: str):
            entry = resolver.resolve_entry(file_name)
            if entry is None:
                raise NTStatusObjectNameNotFound()
            attrs = (
                FILE_ATTRIBUTE.FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE.FILE_ATTRIBUTE_READONLY
                if entry.is_dir
                else FILE_ATTRIBUTE.FILE_ATTRIBUTE_NORMAL | FILE_ATTRIBUTE.FILE_ATTRIBUTE_READONLY
            )
            return attrs, None, False

        @operation
        def open(self, file_name: str, create_options: int, granted_access: int):
            entry = resolver.resolve_entry(file_name)
            if entry is None:
                raise NTStatusObjectNameNotFound()
            return _OpenContext(virtual_path=file_name, entry=entry)

        @operation
        def close(self, file_context: _OpenContext):
            return None

        @operation
        def get_file_info(self, file_context: _OpenContext):
            return _entry_to_info(file_context.entry)

        @operation
        def read_directory(self, file_context: _OpenContext, marker: str | None):
            entries = resolver.list_dir(file_context.virtual_path)
            if entries is None:
                raise NTStatusObjectNameNotFound()
            results = []
            for e in entries:
                info = _entry_to_info(e)
                info["file_name"] = e.name
                results.append(info)
            if marker is not None:
                names = [r["file_name"] for r in results]
                if marker in names:
                    results = results[names.index(marker) + 1 :]
                else:
                    results = []
            return results

        @operation
        def read(self, file_context: _OpenContext, offset: int, length: int):
            if file_context.entry.is_dir:
                raise NTStatusAccessDenied()
            if offset >= file_context.entry.size_bytes:
                raise NTStatusEndOfFile()
            return resolver.read_file_bytes(file_context.virtual_path, offset, length)

    return FileSystem(
        mountpoint,
        _SemanticFS(),
        sector_size=512,
        sectors_per_allocation_unit=1,
        volume_creation_time=_ns_to_filetime(time.time_ns()),
        volume_serial_number=0x5F500001,
        file_info_timeout=1000,
        case_sensitive_search=False,
        case_preserved_names=True,
        unicode_on_disk=True,
        persistent_acls=False,
        post_cleanup_when_modified_only=True,
        um_file_context_is_user_context2=True,
        file_system_name="NextGenFS",
    )


def mount_semantic_drive(
    container: SfsContainer,
    mountpoint: str = "S:",
    volume_label: str = "NextGenFS",
) -> None:
    """Mount a read-only virtual Windows drive (e.g., S:\\) in the foreground until Ctrl+C."""
    fs = _build_filesystem(container, mountpoint=mountpoint, volume_label=volume_label)
    fs.start()
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        fs.stop()


class DriveMountManager:
    """Manages mounting/unmounting the virtual semantic drive cleanly from the GUI / API."""

    def __init__(self, container: SfsContainer) -> None:
        self.container = container
        self._lock = threading.Lock()
        self._fs: Any = None
        self._mountpoint: str | None = None

    def status(self) -> dict[str, Any]:
        ok, message = check_winfsp_available()
        with self._lock:
            return {
                "available": ok,
                "message": None if ok else message,
                "mounted": self._fs is not None,
                "mountpoint": self._mountpoint,
            }

    def mount(self, drive: str = "S:", open_explorer: bool = True) -> dict[str, Any]:
        mp = drive.strip().rstrip("\\").upper()
        if len(mp) == 1:
            mp = f"{mp}:"
        with self._lock:
            if self._fs is not None:
                return self.status()
            fs = _build_filesystem(self.container, mountpoint=mp)
            fs.start()
            self._fs = fs
            self._mountpoint = mp
        if open_explorer and os.name == "nt":
            try:
                subprocess.Popen(["explorer", f"{mp}\\"])
            except Exception:
                pass
        return self.status()

    def unmount(self) -> dict[str, Any]:
        with self._lock:
            fs = self._fs
            self._fs = None
            self._mountpoint = None
        if fs is not None:
            try:
                fs.stop()
            except Exception:
                pass
        return self.status()
