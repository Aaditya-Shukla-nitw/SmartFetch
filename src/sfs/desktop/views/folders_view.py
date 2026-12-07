"""Folder Watch view with one unified Drag-IN sink and simultaneous multi-folder multi-threading."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import subprocess
from typing import Literal

logger = logging.getLogger(__name__)

from PySide6.QtCore import QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sfs.container import SfsContainer
from sfs.desktop.drag_drop import FolderDropZone
from sfs.desktop.theme import make_folder_icon
from sfs.desktop.workers import make_qt_index_worker, make_qt_reconcile_worker

_PATH_ROLE = Qt.ItemDataRole.UserRole + 1
_IDS_ROLE = Qt.ItemDataRole.UserRole + 2  # tuple[int | None, int | None] -> (photo_root_id, doc_root_id)


def open_folder_in_explorer(folder_path: str) -> bool:
    """Open the given folder directly in a separate Windows File Explorer window."""
    p = Path(folder_path)
    if not p.is_dir():
        return False
    subprocess.Popen(["explorer", str(p)])
    return True


class FoldersView(QWidget):
    """Unified Folder Watch screen — one sink routes images to Visual Search and docs to OCR/Text concurrently."""

    counts_changed = Signal()
    busy_changed = Signal(bool, str)

    def __init__(self, container: SfsContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._pool = QThreadPool.globalInstance()
        # Allow multiple dropped folders to run Photo + Document indexing simultaneously
        if self._pool.maxThreadCount() < 8:
            self._pool.setMaxThreadCount(8)

        # Active multi-threaded worker sets (supports simultaneous multi-folder indexing)
        self._active_photo_workers: set = set()
        self._active_doc_workers: set = set()
        self._reconcile_worker = None
        self._last_root_counts: tuple[int, int] = (-1, -1)

        # Poll live counts, current filename, and progress bars while any worker is active
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(350)
        self._progress_timer.timeout.connect(self._poll_live_progress)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(14)

        # Top header
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Folder Watch 🔍")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Drop one or more folders — images go to Visual Search and documents go to text & OCR simultaneously."
        )
        sub.setObjectName("PageSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(sub)
        hdr.addLayout(title_col, 1)

        self._btn_resync = QPushButton("Re-sync All Folders")
        self._btn_resync.setProperty("class", "secondaryBtn")
        self._btn_resync.clicked.connect(self.reconcile_all)
        hdr.addWidget(self._btn_resync)
        layout.addLayout(hdr)

        # Top info / error banner
        self._banner = QFrame()
        self._banner.setObjectName("InfoBanner")
        banner_lay = QHBoxLayout(self._banner)
        banner_lay.setContentsMargins(14, 9, 14, 9)
        self._banner_text = QLabel("")
        self._banner_text.setObjectName("InfoBannerText")
        banner_lay.addWidget(self._banner_text, 1)
        self._banner.hide()
        layout.addWidget(self._banner)

        # Unified single-sink card
        card = QFrame()
        card.setProperty("class", "panelCard")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(18, 16, 18, 16)
        c_lay.setSpacing(12)

        # Live counts header
        counts_hdr = QHBoxLayout()
        w_title = QLabel("Watched Folders")
        w_title.setObjectName("SectionHeading")
        self._photo_count_lbl = QLabel("0 photos")
        self._photo_count_lbl.setObjectName("MutedNote")
        sep_lbl = QLabel("•")
        sep_lbl.setObjectName("MutedNote")
        self._doc_count_lbl = QLabel("0 docs • 0 chunks")
        self._doc_count_lbl.setObjectName("MutedNote")
        counts_hdr.addWidget(w_title)
        counts_hdr.addStretch(1)
        counts_hdr.addWidget(self._photo_count_lbl)
        counts_hdr.addWidget(sep_lbl)
        counts_hdr.addWidget(self._doc_count_lbl)
        c_lay.addLayout(counts_hdr)

        # Independent live Photo progress strip + Pause/Resume
        self._photo_prog_wrap = QWidget()
        pp_lay = QVBoxLayout(self._photo_prog_wrap)
        pp_lay.setContentsMargins(0, 0, 0, 0)
        pp_lay.setSpacing(4)
        pp_top = QHBoxLayout()
        pp_top.setContentsMargins(0, 0, 0, 0)
        pp_top.setSpacing(8)
        self._photo_prog_lbl = QLabel("")
        self._photo_prog_lbl.setProperty("class", "panelProgressText")
        self._btn_pause_photos = QPushButton("Pause")
        self._btn_pause_photos.setProperty("class", "rowActionBtn")
        self._btn_pause_photos.clicked.connect(self._toggle_pause_photos)
        pp_top.addWidget(self._photo_prog_lbl, 1)
        pp_top.addWidget(self._btn_pause_photos)
        self._photo_prog_bar = QProgressBar()
        self._photo_prog_bar.setProperty("class", "panelProgressBar")
        self._photo_prog_bar.setTextVisible(False)
        pp_lay.addLayout(pp_top)
        pp_lay.addWidget(self._photo_prog_bar)
        self._photo_prog_wrap.hide()
        c_lay.addWidget(self._photo_prog_wrap)

        # Independent live Document progress strip + Pause/Resume
        self._doc_prog_wrap = QWidget()
        dp_lay = QVBoxLayout(self._doc_prog_wrap)
        dp_lay.setContentsMargins(0, 0, 0, 0)
        dp_lay.setSpacing(4)
        dp_top = QHBoxLayout()
        dp_top.setContentsMargins(0, 0, 0, 0)
        dp_top.setSpacing(8)
        self._doc_prog_lbl = QLabel("")
        self._doc_prog_lbl.setProperty("class", "panelProgressText")
        self._btn_pause_docs = QPushButton("Pause")
        self._btn_pause_docs.setProperty("class", "rowActionBtn")
        self._btn_pause_docs.clicked.connect(self._toggle_pause_docs)
        dp_top.addWidget(self._doc_prog_lbl, 1)
        dp_top.addWidget(self._btn_pause_docs)
        self._doc_prog_bar = QProgressBar()
        self._doc_prog_bar.setProperty("class", "panelProgressBar")
        self._doc_prog_bar.setTextVisible(False)
        dp_lay.addLayout(dp_top)
        dp_lay.addWidget(self._doc_prog_bar)
        self._doc_prog_wrap.hide()
        c_lay.addWidget(self._doc_prog_wrap)

        # Single unified Drag-IN sink
        self._drop_zone = FolderDropZone(
            "Drag & drop folders here to watch & index",
            "Images → Visual Photo Search  •  PDF, DOCX, TXT, CSV & scans → Documents (multi-threaded)",
            compact=True,
        )
        self._drop_zone.folders_dropped.connect(lambda dirs: self.enqueue_folders(dirs, "both"))
        self._drop_zone.non_folder_dropped.connect(
            lambda: self._show_banner("Please drop a folder (not an individual file) to watch and index it.")
        )
        c_lay.addWidget(self._drop_zone)

        self._folder_icon = make_folder_icon(30)

        self._folder_list = QListWidget()
        self._folder_list.setProperty("class", "folderList")
        self._folder_list.setIconSize(QSize(28, 28))
        self._folder_list.setSpacing(3)
        self._folder_list.itemDoubleClicked.connect(self._on_folder_double_clicked)
        c_lay.addWidget(self._folder_list, 1)

        # Action bar
        btns = QHBoxLayout()
        btn_add = QPushButton("+ Add Folder")
        btn_add.setProperty("class", "primaryBtn")
        btn_add.clicked.connect(self._pick_folder)
        btn_rm = QPushButton("Remove Selected")
        btn_rm.setProperty("class", "dangerBtn")
        btn_rm.clicked.connect(self._remove_selected_folder)
        btns.addWidget(btn_add)
        btns.addStretch(1)
        btns.addWidget(btn_rm)
        c_lay.addLayout(btns)

        layout.addWidget(card, 1)
        self.refresh_lists()

    def _show_banner(self, text: str, *, is_error: bool = False) -> None:
        self._banner_text.setText(text)
        self._banner.setProperty("error", is_error)
        self._banner.style().unpolish(self._banner)
        self._banner.style().polish(self._banner)
        self._banner_text.setProperty("error", is_error)
        self._banner_text.style().unpolish(self._banner_text)
        self._banner_text.style().polish(self._banner_text)
        self._banner.show()

    def show_error(self, message: str) -> None:
        self._show_banner(message, is_error=True)

    def _emit_busy_state(self) -> None:
        photo_busy = bool(self._active_photo_workers)
        doc_busy = bool(self._active_doc_workers)
        rec_busy = self._reconcile_worker is not None

        if rec_busy:
            self.busy_changed.emit(True, "Re-syncing...")
        elif photo_busy and doc_busy:
            self.busy_changed.emit(True, "Indexing Photos & Docs...")
        elif photo_busy:
            self.busy_changed.emit(True, "Indexing Photos...")
        elif doc_busy:
            self.busy_changed.emit(True, "Indexing Docs...")
        else:
            self.busy_changed.emit(False, "Ready")

        if photo_busy or doc_busy or rec_busy:
            if not self._progress_timer.isActive():
                self._progress_timer.start()
        elif self._progress_timer.isActive():
            self._progress_timer.stop()

    def _make_folder_item(
        self,
        path_str: str,
        photo_root_id: int | None,
        doc_root_id: int | None,
    ) -> QListWidgetItem:
        p = Path(path_str)
        display_name = p.name or path_str
        item = QListWidgetItem(self._folder_icon, display_name)
        item.setData(_PATH_ROLE, path_str)
        item.setData(_IDS_ROLE, (photo_root_id, doc_root_id))
        item.setToolTip(f"{path_str}\nDouble-click to open in Windows File Explorer")
        item.setSizeHint(QSize(0, 42))
        return item

    def _on_folder_double_clicked(self, item: QListWidgetItem) -> None:
        path_str = item.data(_PATH_ROLE)
        if not path_str:
            return
        try:
            if not open_folder_in_explorer(str(path_str)):
                self.show_error(f"Folder no longer exists on disk: {path_str}")
        except Exception as exc:
            logger.exception("Failed to open folder in Explorer: %s", path_str)
            self.show_error(f"Could not open folder in Explorer: {exc}")

    def refresh_lists(self) -> None:
        photo_roots = self.container.root_repo.list_roots()
        doc_roots = self.container.doc_root_repo.list_roots()
        self._last_root_counts = (len(photo_roots), len(doc_roots))

        # Merge photo + doc roots by normalized path so each watched folder appears once
        merged: dict[str, list] = {}  # norm_path -> [display_path, photo_id, doc_id]
        for r in photo_roots:
            key = os.path.normcase(r.path)
            entry = merged.setdefault(key, [r.path, None, None])
            entry[1] = r.id
        for r in doc_roots:
            key = os.path.normcase(r.path)
            entry = merged.setdefault(key, [r.path, None, None])
            entry[2] = r.id

        self._folder_list.clear()
        for key in sorted(merged.keys()):
            path_str, p_id, d_id = merged[key]
            self._folder_list.addItem(self._make_folder_item(path_str, p_id, d_id))

        self._update_count_labels()

    def _update_count_labels(self) -> None:
        p_status = self.container.pipeline.get_status()
        d_status = self.container.doc_pipeline.get_status()

        photos = p_status.total_indexed_files
        photo_paused = self.container.pipeline.is_paused
        self._btn_pause_photos.setText("Resume" if photo_paused else "Pause")
        n_photo_workers = len(self._active_photo_workers)
        if n_photo_workers > 0 or p_status.current_file or p_status.queued > 0:
            self._photo_count_lbl.setText(
                f"{photos} photo{'s' if photos != 1 else ''} • {p_status.processed} processed"
            )
            if photo_paused:
                self._photo_prog_lbl.setText(f"Paused — Photos ({photos} indexed)")
                self._photo_prog_bar.setRange(0, 1)
                self._photo_prog_bar.setValue(0)
            else:
                cur_name = Path(p_status.current_file).name if p_status.current_file else "Scanning..."
                folder_note = f" • {n_photo_workers} folders" if n_photo_workers > 1 else ""
                self._photo_prog_lbl.setText(f"Indexing Photos: {cur_name} ({photos} indexed{folder_note})")
                self._photo_prog_bar.setRange(0, 0)
            self._photo_prog_wrap.show()
        else:
            self._photo_count_lbl.setText(f"{photos} photo{'s' if photos != 1 else ''}")
            self._photo_prog_wrap.hide()

        docs = d_status.total_docs
        chunks = d_status.total_chunks
        doc_paused = self.container.doc_pipeline.is_paused
        self._btn_pause_docs.setText("Resume" if doc_paused else "Pause")
        n_doc_workers = len(self._active_doc_workers)
        if n_doc_workers > 0 or d_status.indexing:
            folder_note = f" • {n_doc_workers} folders" if n_doc_workers > 1 else ""
            if d_status.total_to_index > 0:
                self._doc_count_lbl.setText(
                    f"{docs} doc{'s' if docs != 1 else ''} • {chunks} chunks ({d_status.processed}/{d_status.total_to_index})"
                )
                self._doc_prog_bar.setRange(0, d_status.total_to_index)
                self._doc_prog_bar.setValue(min(d_status.processed, d_status.total_to_index))
                if doc_paused:
                    self._doc_prog_lbl.setText(
                        f"Paused — Documents ({d_status.processed}/{d_status.total_to_index}) • {chunks} chunks"
                    )
                else:
                    cur_name = Path(d_status.current_file).name if d_status.current_file else "Processing..."
                    self._doc_prog_lbl.setText(
                        f"Indexing Documents ({d_status.processed}/{d_status.total_to_index}): {cur_name} • {chunks} chunks{folder_note}"
                    )
            else:
                self._doc_count_lbl.setText(
                    f"{docs} doc{'s' if docs != 1 else ''} • {chunks} chunks"
                )
                if doc_paused:
                    self._doc_prog_bar.setRange(0, 1)
                    self._doc_prog_bar.setValue(0)
                    self._doc_prog_lbl.setText("Paused — Documents")
                else:
                    self._doc_prog_bar.setRange(0, 0)
                    self._doc_prog_lbl.setText(f"Scanning documents...{folder_note}")
            self._doc_prog_wrap.show()
        else:
            self._doc_count_lbl.setText(
                f"{docs} doc{'s' if docs != 1 else ''} • {chunks} chunks"
            )
            self._doc_prog_wrap.hide()

        any_bg_active = (
            n_photo_workers > 0
            or n_doc_workers > 0
            or self._reconcile_worker is not None
            or bool(d_status.indexing)
            or bool(p_status.current_file)
            or p_status.queued > 0
        )
        if any_bg_active and not self._progress_timer.isActive():
            self._progress_timer.start()
        elif not any_bg_active and self._progress_timer.isActive():
            self._progress_timer.stop()

    def _toggle_pause_photos(self) -> None:
        if self.container.pipeline.is_paused:
            self.container.pipeline.resume()
        else:
            self.container.pipeline.pause()
        self._update_count_labels()

    def _toggle_pause_docs(self) -> None:
        if self.container.doc_pipeline.is_paused:
            self.container.doc_pipeline.resume()
        else:
            self.container.doc_pipeline.pause()
        self._update_count_labels()

    def _poll_live_progress(self) -> None:
        cur_counts = (
            len(self.container.root_repo.list_roots()),
            len(self.container.doc_root_repo.list_roots()),
        )
        if cur_counts != self._last_root_counts:
            self.refresh_lists()
        else:
            self._update_count_labels()
        self.counts_changed.emit()

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Watch")
        if folder:
            self.enqueue_folders([folder], "both")

    def enqueue_folders(
        self,
        folders: list[str],
        kind: Literal["both", "photos", "docs"] = "both",
    ) -> None:
        """Launch multi-threaded Photo and/or Document workers for all dropped folders simultaneously."""
        if not folders:
            return
        for folder in folders:
            if kind in ("both", "photos"):
                self._launch_photo_worker(folder)
            if kind in ("both", "docs"):
                self._launch_doc_worker(folder)
        self._update_count_labels()
        self._emit_busy_state()

    def _launch_photo_worker(self, folder: str) -> None:
        worker = make_qt_index_worker(self.container, folder, "photos")
        self._active_photo_workers.add(worker)
        worker.signals.finished.connect(lambda k, s, w=worker: self._on_photo_done(w, k, s))
        worker.signals.failed.connect(lambda err, w=worker: self._on_photo_failed(w, err))
        self._photo_prog_lbl.setText(f"Starting photo index: {Path(folder).name}...")
        self._photo_prog_bar.setRange(0, 0)
        self._photo_prog_wrap.show()
        self._pool.start(worker)

    def _launch_doc_worker(self, folder: str) -> None:
        worker = make_qt_index_worker(self.container, folder, "docs")
        self._active_doc_workers.add(worker)
        worker.signals.finished.connect(lambda k, s, w=worker: self._on_doc_done(w, k, s))
        worker.signals.failed.connect(lambda err, w=worker: self._on_doc_failed(w, err))
        self._doc_prog_lbl.setText(f"Starting document index: {Path(folder).name}...")
        self._doc_prog_bar.setRange(0, 0)
        self._doc_prog_wrap.show()
        self._pool.start(worker)

    def _on_photo_done(self, worker, _kind: str, summary: dict) -> None:
        self._active_photo_workers.discard(worker)
        self.container.monitor.sync_roots()
        indexed = summary.get("indexed", 0)
        skipped = summary.get("skipped", 0)
        self._show_banner(f"Photo indexing complete — {indexed} new, {skipped} unchanged.")
        self.refresh_lists()
        self.counts_changed.emit()
        self._emit_busy_state()

    def _on_photo_failed(self, worker, err: str) -> None:
        self._active_photo_workers.discard(worker)
        logger.error("Photo indexing failed: %s", err)
        self.show_error(f"Photo indexing failed: {err}")
        self._update_count_labels()
        self._emit_busy_state()

    def _on_doc_done(self, worker, _kind: str, summary: dict) -> None:
        self._active_doc_workers.discard(worker)
        indexed = summary.get("indexed", 0)
        skipped = summary.get("skipped", 0)
        failed = summary.get("failed", 0)
        if failed > 0:
            self.show_error(
                f"Document indexing finished with {failed} failed file(s) ({indexed} indexed, {skipped} unchanged)."
            )
        else:
            self._show_banner(
                f"Document indexing complete — {indexed} indexed, {skipped} unchanged."
            )
        self.refresh_lists()
        self.counts_changed.emit()
        self._emit_busy_state()

    def _on_doc_failed(self, worker, err: str) -> None:
        self._active_doc_workers.discard(worker)
        logger.error("Document indexing failed: %s", err)
        self.show_error(f"Document indexing failed: {err}")
        self._update_count_labels()
        self._emit_busy_state()

    def _remove_selected_folder(self) -> None:
        item = self._folder_list.currentItem()
        if item is None:
            return
        ids = item.data(_IDS_ROLE) or (None, None)
        photo_id, doc_id = ids
        if photo_id is not None:
            self.container.pipeline.cancel_root(int(photo_id))
            self.container.root_repo.remove_root(int(photo_id), purge_files=True)
            self.container.monitor.sync_roots()
        if doc_id is not None:
            self.container.doc_pipeline.remove_root(int(doc_id))
        self.refresh_lists()
        self.counts_changed.emit()
        self._show_banner("Removed watched folder and cleaned up its photo & document index entries.")

    def reconcile_all(self) -> None:
        if self._reconcile_worker is not None:
            return
        self._btn_resync.setEnabled(False)
        self._show_banner("Re-syncing watched folders in parallel...")
        worker = make_qt_reconcile_worker(self.container)
        self._reconcile_worker = worker
        worker.signals.finished.connect(self._on_reconcile_done)
        worker.signals.failed.connect(self._on_reconcile_failed)
        self._emit_busy_state()
        self._pool.start(worker)

    def _on_reconcile_done(self, _summary: dict) -> None:
        self._reconcile_worker = None
        self._btn_resync.setEnabled(True)
        self.refresh_lists()
        self.counts_changed.emit()
        self._show_banner("All watched folders are up to date.")
        self._emit_busy_state()

    def _on_reconcile_failed(self, err: str) -> None:
        self._reconcile_worker = None
        self._btn_resync.setEnabled(True)
        logger.error("Re-sync failed: %s", err)
        self.show_error(f"Re-sync failed: {err}")
        self._emit_busy_state()
