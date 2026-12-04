"""Watchdog filesystem observer with write-burst debouncing."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from sfs.config import Settings
from sfs.platform.base import PlatformAdapter
from sfs.storage.repositories import WatchRootRepository
from sfs.watcher.reconciler import PathReconciler

logger = logging.getLogger(__name__)


class _DebouncedRootHandler(FileSystemEventHandler):
    """Forwards OS file events to PathReconciler while debouncing rapid write bursts."""

    def __init__(
        self,
        reconciler: PathReconciler,
        platform: PlatformAdapter,
        root_id: int | None,
        debounce_seconds: float,
    ) -> None:
        super().__init__()
        self.reconciler = reconciler
        self.platform = platform
        self.root_id = root_id
        self.debounce_seconds = max(0.05, float(debounce_seconds))
        self._lock = threading.Lock()
        self._timers: dict[str, threading.Timer] = {}

    def _schedule_create_or_modify(self, raw_path: str) -> None:
        canon = self.platform.normalize_path(raw_path)

        def _fire() -> None:
            with self._lock:
                self._timers.pop(canon, None)
            self.reconciler.handle_created_or_modified(canon, root_id=self.root_id)

        with self._lock:
            existing = self._timers.pop(canon, None)
            if existing is not None:
                existing.cancel()
            t = threading.Timer(self.debounce_seconds, _fire)
            t.daemon = True
            self._timers[canon] = t
            t.start()

    def cancel_pending_for(self, raw_path: str) -> None:
        canon = self.platform.normalize_path(raw_path)
        with self._lock:
            t = self._timers.pop(canon, None)
            if t is not None:
                t.cancel()

    def close(self) -> None:
        with self._lock:
            for t in self._timers.values():
                t.cancel()
            self._timers.clear()

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._schedule_create_or_modify(str(event.src_path))

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._schedule_create_or_modify(str(event.src_path))

    def on_moved(self, event: FileSystemEvent) -> None:
        src = str(event.src_path)
        dst = str(getattr(event, "dest_path", ""))
        if not dst:
            return
        self.cancel_pending_for(src)
        self.cancel_pending_for(dst)
        self.reconciler.handle_moved(
            src,
            dst,
            is_directory=bool(event.is_directory),
            root_id=self.root_id,
        )

    def on_deleted(self, event: FileSystemEvent) -> None:
        src = str(event.src_path)
        self.cancel_pending_for(src)
        self.reconciler.handle_deleted(src, is_directory=bool(event.is_directory))


class FileSystemMonitor:
    """Manages active watchdog observers across all registered watched_roots."""

    def __init__(
        self,
        *,
        settings: Settings,
        platform: PlatformAdapter,
        root_repo: WatchRootRepository,
        reconciler: PathReconciler,
    ) -> None:
        self.settings = settings
        self.platform = platform
        self.root_repo = root_repo
        self.reconciler = reconciler
        self._observer: Observer | None = None
        self._watches: dict[str, tuple[object, _DebouncedRootHandler]] = {}
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        return self._observer is not None and self._observer.is_alive()

    def start(self) -> None:
        with self._lock:
            if self._observer is None or not self._observer.is_alive():
                self._observer = Observer()
                self._observer.daemon = True
                self._observer.start()
        self.sync_roots()

    def sync_roots(self) -> None:
        """Ensure watchdog schedules match current watched_roots in DB."""
        with self._lock:
            if self._observer is None:
                return
            desired = {
                r.path: r for r in self.root_repo.list_roots() if Path(r.path).is_dir()
            }
            # Unschedule removed roots
            for existing_path in list(self._watches.keys()):
                if existing_path not in desired:
                    watch, handler = self._watches.pop(existing_path)
                    handler.close()
                    try:
                        self._observer.unschedule(watch)
                    except Exception:
                        pass

            # Schedule new roots
            newly_scheduled = False
            for path_str, root_rec in desired.items():
                if path_str not in self._watches:
                    handler = _DebouncedRootHandler(
                        reconciler=self.reconciler,
                        platform=self.platform,
                        root_id=root_rec.id,
                        debounce_seconds=self.settings.watcher_debounce_seconds,
                    )
                    watch = self._observer.schedule(
                        handler, path_str, recursive=root_rec.recursive
                    )
                    self._watches[path_str] = (watch, handler)
                    newly_scheduled = True

        if newly_scheduled:
            # Allow Windows ReadDirectoryChangesW emitter thread to attach directory handle
            time.sleep(0.08)

    def watch_adhoc_directory(
        self, folder: Path | str, *, root_id: int | None = None, recursive: bool = True
    ) -> None:
        canon = self.platform.normalize_path(folder)
        if root_id is None:
            rec = self.root_repo.add_root(canon, recursive=recursive)
            root_id = rec.id
        if not self.is_running:
            self.start()
        else:
            self.sync_roots()

    def stop(self) -> None:
        with self._lock:
            for _, handler in self._watches.values():
                handler.close()
            self._watches.clear()
            obs = self._observer
            self._observer = None
        if obs is not None:
            obs.stop()
            obs.join(timeout=5.0)
        self.reconciler.flush_pending_deletes()
