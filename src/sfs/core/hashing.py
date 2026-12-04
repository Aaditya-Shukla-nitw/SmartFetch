"""Streaming file content hashing utilities."""

from __future__ import annotations

import hashlib
from pathlib import Path


def compute_sha256(path: Path | str, chunk_size: int = 1024 * 1024) -> str:
    """Compute hex SHA-256 digest of a file without loading it all into RAM."""
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk_size)
            if not block:
                break
            hasher.update(block)
    return hasher.hexdigest()
