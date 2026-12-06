"""Pure-Python virtual directory resolver for S:\\ semantic folders and ad-hoc _search\\<query>."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import threading
import time

from sfs.core.types import SearchQuery
from sfs.search.engine import SearchEngine
from sfs.storage.repositories import VirtualFolderRepository


@dataclass(frozen=True)
class VirtualEntry:
    """Represents a virtual directory or a real image exposed through S:\\."""

    name: str
    is_dir: bool
    real_path: str | None = None
    size_bytes: int = 0
    mtime_ns: int = 0


def _split_virtual_path(vpath: str) -> list[str]:
    clean = vpath.replace("/", "\\").strip("\\")
    if not clean:
        return []
    return [part for part in clean.split("\\") if part and part != "."]


class SemanticTreeResolver:
    """Maps virtual paths under S:\\ to saved semantic folders and real image files on disk.

    Layout:
      \\                       -> saved virtual folders + `_search`
      \\<FolderName>           -> ranked search results for that saved folder
      \\<FolderName>\\01_a.jpg -> real file bytes streamed directly from C:\\ / D:\\
      \\_search\\<any query>   -> ad-hoc live semantic search folder on the fly
    """

    ADHOC_ROOT = "_search"

    def __init__(
        self,
        *,
        vfolder_repo: VirtualFolderRepository,
        search_engine: SearchEngine,
        cache_ttl_seconds: float = 5.0,
        adhoc_top_k: int = 25,
    ) -> None:
        self.vfolder_repo = vfolder_repo
        self.search_engine = search_engine
        self.cache_ttl_seconds = cache_ttl_seconds
        self.adhoc_top_k = adhoc_top_k
        self._lock = threading.Lock()
        # (query_lower, top_k) -> (expires_at, list[VirtualEntry])
        self._cache: dict[tuple[str, int], tuple[float, list[VirtualEntry]]] = {}

    def invalidate_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def _run_cached_search(self, query: str, top_k: int) -> list[VirtualEntry]:
        key = (query.strip().lower(), int(top_k))
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None and cached[0] > now:
                return cached[1]

        hits = self.search_engine.search(SearchQuery(query=query, limit=top_k))
        entries: list[VirtualEntry] = []
        used_names: set[str] = set()
        width = max(2, len(str(len(hits))))

        for rank, hit in enumerate(hits, start=1):
            p = Path(hit.path)
            if not p.is_file():
                continue
            # Rank prefix keeps Windows Explorer sorted by visual similarity (#1 first)
            candidate_name = f"{rank:0{width}d}_{hit.filename}"
            if candidate_name.lower() in used_names:
                stem, suf = Path(candidate_name).stem, Path(candidate_name).suffix
                candidate_name = f"{stem}_{hit.file_id}{suf}"
            used_names.add(candidate_name.lower())

            entries.append(
                VirtualEntry(
                    name=candidate_name,
                    is_dir=False,
                    real_path=hit.path,
                    size_bytes=hit.size_bytes,
                    mtime_ns=hit.mtime_ns,
                )
            )

        with self._lock:
            self._cache[key] = (now + self.cache_ttl_seconds, entries)
        return entries

    def _query_for_folder(self, parts: list[str]) -> tuple[str, int] | None:
        if len(parts) == 1:
            vf = self.vfolder_repo.get_by_name(parts[0])
            if vf is not None:
                return (vf.query, vf.top_k)
            return None
        if len(parts) == 2 and parts[0].lower() == self.ADHOC_ROOT:
            q = parts[1].strip()
            if q:
                return (q, self.adhoc_top_k)
        return None

    def resolve_entry(self, virtual_path: str) -> VirtualEntry | None:
        """Resolve any virtual path to its directory or file entry, or None if not found."""
        parts = _split_virtual_path(virtual_path)
        now_ns = time.time_ns()

        if not parts:
            return VirtualEntry(name="", is_dir=True, mtime_ns=now_ns)

        # Top-level `_search` container folder
        if len(parts) == 1 and parts[0].lower() == self.ADHOC_ROOT:
            return VirtualEntry(name=self.ADHOC_ROOT, is_dir=True, mtime_ns=now_ns)

        # Saved semantic folder (`\Suits`) or ad-hoc search folder (`\_search\red car`)
        q_info = self._query_for_folder(parts)
        if q_info is not None:
            return VirtualEntry(name=parts[-1], is_dir=True, mtime_ns=now_ns)

        # File inside a saved folder (`\Suits\01_DSC_002.png`) or ad-hoc folder (`\_search\red car\01_x.jpg`)
        parent_parts = parts[:-1]
        target_name = parts[-1].lower()
        parent_q = self._query_for_folder(parent_parts)
        if parent_q is not None:
            for entry in self._run_cached_search(parent_q[0], parent_q[1]):
                if entry.name.lower() == target_name:
                    return entry

        return None

    def list_dir(self, virtual_path: str) -> list[VirtualEntry] | None:
        """List directory contents for a virtual folder path, or None if not a directory."""
        parts = _split_virtual_path(virtual_path)
        now_ns = time.time_ns()

        if not parts:
            items = [
                VirtualEntry(name=vf.name, is_dir=True, mtime_ns=now_ns)
                for vf in self.vfolder_repo.list_folders()
            ]
            items.append(VirtualEntry(name=self.ADHOC_ROOT, is_dir=True, mtime_ns=now_ns))
            return items

        if len(parts) == 1 and parts[0].lower() == self.ADHOC_ROOT:
            # Ad-hoc root is navigable directly via `S:\_search\<anything>`
            return []

        q_info = self._query_for_folder(parts)
        if q_info is not None:
            return self._run_cached_search(q_info[0], q_info[1])

        return None

    def read_file_bytes(self, virtual_path: str, offset: int, length: int) -> bytes:
        entry = self.resolve_entry(virtual_path)
        if entry is None or entry.is_dir or not entry.real_path:
            raise FileNotFoundError(virtual_path)
        with open(entry.real_path, "rb") as f:
            f.seek(max(0, int(offset)))
            return f.read(max(0, int(length)))
