"""Dependency wiring container for CLI, FastAPI server, and tests."""

from __future__ import annotations

from sfs.config import Settings
from sfs.ingestion.pipeline import IndexingPipeline
from sfs.models.base import VisionEmbedder
from sfs.models.vision_clip import MobileClipVisionEmbedder
from sfs.platform.base import PlatformAdapter
from sfs.platform.windows import get_platform_adapter
from sfs.search.engine import SearchEngine
from sfs.storage.db import Database
from sfs.storage.repositories import (
    FileRepository,
    SearchRepository,
    VirtualFolderRepository,
    WatchRootRepository,
)
from sfs.vfs.drive import DriveMountManager
from sfs.watcher.monitor import FileSystemMonitor
from sfs.watcher.reconciler import EventCallback, PathReconciler


class SfsContainer:
    """Holds initialized repositories, vision embedder, pipeline, watcher, and search engine."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        platform: PlatformAdapter | None = None,
        vision_embedder: VisionEmbedder | None = None,
        on_watcher_event: EventCallback | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.settings.ensure_dirs()
        self.platform = platform or get_platform_adapter()

        self.vision_embedder = vision_embedder or MobileClipVisionEmbedder(
            repo_id=self.settings.vision_repo_id,
            dim=self.settings.vision_dim,
            cache_dir=self.settings.model_cache_dir,
            use_directml=self.settings.use_directml,
            enable_cpu_mem_arena=self.settings.onnx_enable_cpu_mem_arena,
        )

        self.db = Database(
            self.settings.db_path,
            vision_dim=self.vision_embedder.dim,
            vision_model_id=self.vision_embedder.model_id,
        )
        self.root_repo = WatchRootRepository(self.db)
        self.file_repo = FileRepository(self.db)
        self.search_repo = SearchRepository(self.db)
        self.vfolder_repo = VirtualFolderRepository(self.db)

        self.pipeline = IndexingPipeline(
            settings=self.settings,
            platform=self.platform,
            file_repo=self.file_repo,
            root_repo=self.root_repo,
            vision_embedder=self.vision_embedder,
        )
        self.reconciler = PathReconciler(
            settings=self.settings,
            platform=self.platform,
            file_repo=self.file_repo,
            root_repo=self.root_repo,
            pipeline=self.pipeline,
            on_event=on_watcher_event,
        )
        self.monitor = FileSystemMonitor(
            settings=self.settings,
            platform=self.platform,
            root_repo=self.root_repo,
            reconciler=self.reconciler,
        )
        self.search_engine = SearchEngine(
            platform=self.platform,
            file_repo=self.file_repo,
            search_repo=self.search_repo,
            vision_embedder=self.vision_embedder,
            candidate_pool=self.settings.binary_candidate_pool,
        )
        self.drive_manager = DriveMountManager(self)

    def start_background_services(self, reconcile_on_start: bool = True) -> None:
        self.pipeline.start_worker()
        if reconcile_on_start:
            self.reconciler.reconcile_all_roots()
        self.monitor.start()

    def close(self) -> None:
        self.drive_manager.unmount()
        self.monitor.stop()
        self.pipeline.stop_worker()
        self.db.close()
