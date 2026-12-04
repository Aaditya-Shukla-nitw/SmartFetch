"""Embedded SQLite + FTS5 + sqlite-vec storage layer."""

from sfs.storage.db import Database
from sfs.storage.repositories import FileRepository, SearchRepository, WatchRootRepository

__all__ = ["Database", "FileRepository", "SearchRepository", "WatchRootRepository"]
