"""Platform-agnostic interfaces for OS file identity and path handling."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class FileIdentity:
    """OS-level file identity used to detect moves/renames without re-embedding."""

    volume_id: int | None
    file_index: int | None
    size_bytes: int
    mtime_ns: int


class PlatformAdapter(Protocol):
    """Cross-platform contract for file identity, path canonicalization, and app discovery."""

    def normalize_path(self, path: Path | str) -> str:
        """Return canonical absolute path string for consistent DB storage."""
        ...

    def get_file_identity(self, path: Path | str) -> FileIdentity:
        """Return OS volume + file index (NTFS file ID or POSIX inode) and stat metadata."""
        ...

    def is_hidden_or_system(self, path: Path) -> bool:
        """Return True if file/directory carries OS hidden/system attributes."""
        ...

    def lower_process_priority(self) -> bool:
        """Lower OS scheduling priority so background indexing never freezes user apps."""
        ...
