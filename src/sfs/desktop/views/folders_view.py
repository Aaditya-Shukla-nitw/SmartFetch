"""Folders management view with independent parallel Photo and Document & OCR workers."""

from __future__ import annotations

from collections import deque
import logging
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


def open_folder_in_explorer(folder_path: str) -> bool:
    """Open the given folder directly in a separate Windows File Explorer window."""
    p = Path(folder_path)
    if not p.is_dir():
        return False
    subprocess.Popen(["explorer", str(p)])
    return True


class FoldersView(QWidget):
    """Manage Photo folders and Document/OCR folders with independent parallel background workers."""

    counts_changed = Signal()
    busy_changed = Signal(bool, str)

    def __init__(self, container: SfsContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._pool = QThreadPool.globalInstance()
        # Ensure pool has plenty of threads so Photo indexing, Doc indexing, and Re-sync never block each other
        if self._pool.maxThreadCount() < 4:
            self._pool.setMaxThreadCount(4)

        # Independent worker queues & active slots (Photos never wait for Docs, Docs never wait for Photos)
        self._photo_queue: deque[str] = deque()
        self._doc_queue: deque[str] = deque()
        self._photo_worker = None
        self._doc_worker = None
        self._reconcile_worker = None
        self._last_root_counts: tuple[int, int] = (-1, -1)

        # Poll live counts, current filename, and progress bars while any worker is active
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(350)
        self._progress_timer.timeout.connect(self._poll_live_progress)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(16)

        # Top header
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Indexed Folders")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Photo folders and Document/OCR folders run on independent parallel workers so neither blocks the other."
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

        # Top info banner (for global notices like re-sync or drop hints)
        self._banner = QFrame()
        self._banner.setObjectName("InfoBanner")
        banner_lay = QHBoxLayout(self._banner)
        banner_lay.setContentsMargins(14, 9, 14, 9)
        self._banner_text = QLabel("")
        self._banner_text.setObjectName("InfoBannerText")
        banner_lay.addWidget(self._banner_text, 1)
        self._banner.hide()
        layout.addWidget(self._banner)

        # Two side-by-side panels: Photos (left) | Documents & OCR (right)
        cols = QHBoxLayout()
        cols.setSpacing(16)

        # --- Left: Photo Folders ---
        photo_card = QFrame()
        photo_card.setProperty("class", "panelCard")
        p_lay = QVBoxLayout(photo_card)
        p_lay.setContentsMargins(16, 16, 16, 16)
        p_lay.setSpacing(10)

        p_hdr = QHBoxLayout()
        p_title = QLabel("Photo Folders (Visual Search)")
        p_title.setObjectName("SectionHeading")
        self._photo_count_lbl = QLabel("0 photos")
        self._photo_count_lbl.setObjectName("MutedNote")
        p_hdr.addWidget(p_title)
        p_hdr.addStretch(1)
        p_hdr.addWidget(self._photo_count_lbl)
        p_lay.addLayout(p_hdr)

        # Per-panel live Photo progress strip + independent Pause/Resume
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
        p_lay.addWidget(self._photo_prog_wrap)

        self._photo_drop = FolderDropZone(
            "Drag & drop photo folders here",
            "JPG, PNG, WEBP, HEIC — runs in its own parallel worker",
            compact=True,
        )
        self._photo_drop.folders_dropped.connect(lambda dirs: self.enqueue_folders(dirs, "photos"))
        self._photo_drop.non_folder_dropped.connect(
            lambda: self._show_banner("Please drop a folder (not an individual file) to add it to Photos.")
        )
        p_lay.addWidget(self._photo_drop)

        self._folder_icon = make_folder_icon(30)

        self._photo_list = QListWidget()
        self._photo_list.setProperty("class", "folderList")
        self._photo_list.setIconSize(QSize(28, 28))
        self._photo_list.setSpacing(3)
        self._photo_list.itemDoubleClicked.connect(self._on_folder_double_clicked)
        p_lay.addWidget(self._photo_list, 1)

        p_btns = QHBoxLayout()
        btn_add_p = QPushButton("+ Add Photo Folder")
        btn_add_p.setProperty("class", "primaryBtn")
        btn_add_p.clicked.connect(lambda: self._pick_folder("photos"))
        btn_rm_p = QPushButton("Remove Selected")
        btn_rm_p.setProperty("class", "dangerBtn")
        btn_rm_p.clicked.connect(self._remove_photo_root)
        p_btns.addWidget(btn_add_p)
        p_btns.addStretch(1)
        p_btns.addWidget(btn_rm_p)
        p_lay.addLayout(p_btns)

        # --- Right: Document & OCR Folders ---
        doc_card = QFrame()
        doc_card.setProperty("class", "panelCard")
        d_lay = QVBoxLayout(doc_card)
        d_lay.setContentsMargins(16, 16, 16, 16)
        d_lay.setSpacing(10)

        d_hdr = QHBoxLayout()
        d_title = QLabel("Document & OCR Folders")
        d_title.setObjectName("SectionHeading")
        self._doc_count_lbl = QLabel("0 docs • 0 chunks")
        self._doc_count_lbl.setObjectName("MutedNote")
        d_hdr.addWidget(d_title)
        d_hdr.addStretch(1)
        d_hdr.addWidget(self._doc_count_lbl)
        d_lay.addLayout(d_hdr)

        # Per-panel live Document progress strip + independent Pause/Resume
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
        d_lay.addWidget(self._doc_prog_wrap)

        self._doc_drop = FolderDropZone(
            "Drag & drop document folders here",
            "PDF, DOCX, TXT, MD, CSV & scans — runs in its own parallel worker",
            compact=True,
        )
        self._doc_drop.folders_dropped.connect(lambda dirs: self.enqueue_folders(dirs, "docs"))
        self._doc_drop.non_folder_dropped.connect(
            lambda: self._show_banner("Please drop a folder (not an individual file) to add it to Documents & OCR.")
        )
        d_lay.addWidget(self._doc_drop)

        self._doc_list = QListWidget()
        self._doc_list.setProperty("class", "folderList")
        self._doc_list.setIconSize(QSize(28, 28))
        self._doc_list.setSpacing(3)
        self._doc_list.itemDoubleClicked.connect(self._on_folder_double_clicked)
        d_lay.addWidget(self._doc_list, 1)

        d_btns = QHBoxLayout()
        btn_add_d = QPushButton("+ Add Document Folder")
        btn_add_d.setProperty("class", "primaryBtn")
        btn_add_d.clicked.connect(lambda: self._pick_folder("docs"))
        btn_rm_d = QPushButton("Remove Selected")
        btn_rm_d.setProperty("class", "dangerBtn")
        btn_rm_d.clicked.connect(self._remove_doc_root)
        d_btns.addWidget(btn_add_d)
        d_btns.addStretch(1)
        d_btns.addWidget(btn_rm_d)
        d_lay.addLayout(d_btns)

        cols.addWidget(photo_card, 1)
        cols.addWidget(doc_card, 1)
        layout.addLayout(cols, 1)

        self.refresh_lists()

    def _show_banner(self, text: str, *, is_error: bool = False) -> None:
        self._banner_text.setText(text)
        self._banner.setProperty("error", is_error)
        self._banner_text.setProperty("error", is_error)
        self._banner.style().unpolish(self._banner)
        self._banner.style().polish(self._banner)
        self._banner_text.style().unpolish(self._banner_text)
        self._banner_text.style().polish(self._banner_text)
        self._banner.setVisible(bool(text))

    def show_error(self, text: str) -> None:
        self._show_banner(text, is_error=True)

    def _emit_busy_state(self) -> None:
        parts: list[str] = []
        if self._photo_worker is not None:
            parts.append("Photos")
        if self._doc_worker is not None:
            parts.append("Docs")
        if self._reconcile_worker is not None:
            parts.append("Re-sync")

        if parts:
            self.busy_changed.emit(True, f"Indexing {' & '.join(parts)}...")
            if not self._progress_timer.isActive():
                self._progress_timer.start()
        else:
            self._progress_timer.stop()
            self.busy_changed.emit(False, "Ready")

    def _make_folder_item(self, root_id: int, raw_path: str) -> QListWidgetItem:
        p = Path(raw_path)
        display_name = p.name or raw_path
        item = QListWidgetItem(self._folder_icon, display_name)
        item.setData(Qt.ItemDataRole.UserRole, root_id)
        item.setData(_PATH_ROLE, raw_path)
        item.setToolTip(f"{raw_path}\nDouble-click to open in File Explorer")
        return item

    def _on_folder_double_clicked(self, item: QListWidgetItem) -> None:
        folder_path = str(item.data(_PATH_ROLE) or "")
        if folder_path and not open_folder_in_explorer(folder_path):
            self.show_error(f"Folder no longer exists on disk: {folder_path}")

    def refresh_lists(self) -> None:
        photo_roots = self.container.root_repo.list_roots()
        doc_roots = self.container.doc_root_repo.list_roots()
        self._last_root_counts = (len(photo_roots), len(doc_roots))

        self._photo_list.clear()
        for r in photo_roots:
            self._photo_list.addItem(self._make_folder_item(r.id, r.path))

        self._doc_list.clear()
        for r in doc_roots:
            self._doc_list.addItem(self._make_folder_item(r.id, r.path))

        self._update_count_labels()

    def _update_count_labels(self) -> None:
        p_status = self.container.pipeline.get_status()
        d_status = self.container.doc_pipeline.get_status()

        photos = p_status.total_indexed_files
        photo_paused = self.container.pipeline.is_paused
        self._btn_pause_photos.setText("Resume" if photo_paused else "Pause")
        if self._photo_worker is not None or p_status.current_file or p_status.queued > 0:
            self._photo_count_lbl.setText(
                f"{photos} photo{'s' if photos != 1 else ''} • {p_status.processed} processed"
            )
            if photo_paused:
                self._photo_prog_lbl.setText(f"Paused — Photos ({photos} indexed)")
                self._photo_prog_bar.setRange(0, 1)
                self._photo_prog_bar.setValue(0)
            else:
                cur_name = Path(p_status.current_file).name if p_status.current_file else "Scanning..."
                self._photo_prog_lbl.setText(f"Indexing Photos: {cur_name} ({photos} indexed)")
                self._photo_prog_bar.setRange(0, 0)  # Smooth indeterminate pulse while scanning photos
            self._photo_prog_wrap.show()
        else:
            self._photo_count_lbl.setText(f"{photos} photo{'s' if photos != 1 else ''}")
            self._photo_prog_wrap.hide()

        docs = d_status.total_docs
        chunks = d_status.total_chunks
        doc_paused = self.container.doc_pipeline.is_paused
        self._btn_pause_docs.setText("Resume" if doc_paused else "Pause")
        if self._doc_worker is not None or d_status.indexing:
            if d_status.total_to_index > 0:
                self._doc_count_lbl.setText(
                    f"{docs} doc{'s' if docs != 1 else ''} • {chunks} chunks ({d_status.processed}/{d_status.total_to_index})"
                )
                self._doc_prog_bar.setRange(0, d_status.total_to_index)
                self._doc_prog_bar.setValue(min(d_status.processed, d_status.total_to_index))
                if doc_paused:
                    self._doc_prog_lbl.setText(
                        f"Paused — Docs ({d_status.processed}/{d_status.total_to_index}) • {chunks} chunks"
                    )
                else:
                    cur_name = Path(d_status.current_file).name if d_status.current_file else "Processing..."
                    self._doc_prog_lbl.setText(
                        f"Indexing Docs ({d_status.processed}/{d_status.total_to_index}): {cur_name} • {chunks} chunks"
                    )
            else:
                self._doc_count_lbl.setText(
                    f"{docs} doc{'s' if docs != 1 else ''} • {chunks} chunks"
                )
                if doc_paused:
                    self._doc_prog_bar.setRange(0, 1)
                    self._doc_prog_bar.setValue(0)
                    self._doc_prog_lbl.setText("Paused — Documents & OCR")
                else:
                    self._doc_prog_bar.setRange(0, 0)
                    self._doc_prog_lbl.setText("Scanning document folder...")
            self._doc_prog_wrap.show()
        else:
            self._doc_count_lbl.setText(
                f"{docs} doc{'s' if docs != 1 else ''} • {chunks} chunks"
            )
            self._doc_prog_wrap.hide()

        # Keep live polling active whenever EITHER manual workers OR startup reconciliation is indexing
        any_bg_active = (
            self._photo_worker is not None
            or self._doc_worker is not None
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
        # Refresh folder lists automatically as soon as a newly started worker registers its root
        cur_counts = (
            len(self.container.root_repo.list_roots()),
            len(self.container.doc_root_repo.list_roots()),
        )
        if cur_counts != self._last_root_counts:
            self.refresh_lists()
        else:
            self._update_count_labels()
        self.counts_changed.emit()

    def _pick_folder(self, kind: Literal["photos", "docs"]) -> None:
        title = "Select Photo Folder" if kind == "photos" else "Select Document & OCR Folder"
        folder = QFileDialog.getExistingDirectory(self, title)
        if folder:
            self.enqueue_folders([folder], kind)

    def enqueue_folders(self, folders: list[str], kind: Literal["photos", "docs"]) -> None:
        """Queue folders onto their own independent worker lane (Photos and Docs run in parallel)."""
        if kind == "photos":
            for f in folders:
                self._photo_queue.append(f)
            if self._photo_worker is None:
                self._start_next_photo()
        else:
            for f in folders:
                self._doc_queue.append(f)
            if self._doc_worker is None:
                self._start_next_doc()

    def _start_next_photo(self) -> None:
        if not self._photo_queue:
            self._photo_worker = None
            self._update_count_labels()
            self._emit_busy_state()
            return
        folder = self._photo_queue.popleft()
        self._photo_prog_lbl.setText(f"Starting photo index: {Path(folder).name}...")
        self._photo_prog_bar.setRange(0, 0)
        self._photo_prog_wrap.show()

        worker = make_qt_index_worker(self.container, folder, "photos")
        self._photo_worker = worker
        worker.signals.finished.connect(self._on_photo_done)
        worker.signals.failed.connect(self._on_photo_failed)
        self._emit_busy_state()
        self._pool.start(worker)

    def _start_next_doc(self) -> None:
        if not self._doc_queue:
            self._doc_worker = None
            self._update_count_labels()
            self._emit_busy_state()
            return
        folder = self._doc_queue.popleft()
        self._doc_prog_lbl.setText(f"Starting document index: {Path(folder).name}...")
        self._doc_prog_bar.setRange(0, 0)
        self._doc_prog_wrap.show()

        worker = make_qt_index_worker(self.container, folder, "docs")
        self._doc_worker = worker
        worker.signals.finished.connect(self._on_doc_done)
        worker.signals.failed.connect(self._on_doc_failed)
        self._emit_busy_state()
        self._pool.start(worker)

    def _on_photo_done(self, _kind: str, summary: dict) -> None:
        self._photo_worker = None
        self.container.monitor.sync_roots()
        indexed = summary.get("indexed", 0)
        skipped = summary.get("skipped", 0)
        self._show_banner(f"Photo indexing complete — {indexed} new, {skipped} unchanged.")
        self.refresh_lists()
        self.counts_changed.emit()
        self._start_next_photo()

    def _on_photo_failed(self, err: str) -> None:
        self._photo_worker = None
        logger.error("Photo indexing failed: %s", err)
        self.show_error(f"Photo indexing failed: {err}")
        self._start_next_photo()

    def _on_doc_done(self, _kind: str, summary: dict) -> None:
        self._doc_worker = None
        indexed = summary.get("indexed", 0)
        skipped = summary.get("skipped", 0)
        failed = summary.get("failed", 0)
        if failed > 0:
            self.show_error(
                f"Document & OCR indexing finished with {failed} failed file(s) ({indexed} indexed, {skipped} unchanged)."
            )
        else:
            self._show_banner(
                f"Document & OCR indexing complete — {indexed} indexed, {skipped} unchanged."
            )
        self.refresh_lists()
        self.counts_changed.emit()
        self._start_next_doc()

    def _on_doc_failed(self, err: str) -> None:
        self._doc_worker = None
        logger.error("Document indexing failed: %s", err)
        self.show_error(f"Document indexing failed: {err}")
        self._start_next_doc()

    def _remove_photo_root(self) -> None:
        item = self._photo_list.currentItem()
        if item is None:
            return
        root_id = int(item.data(Qt.ItemDataRole.UserRole))
        self.container.pipeline.cancel_root(root_id)
        self.container.root_repo.remove_root(root_id, purge_files=True)
        self.container.monitor.sync_roots()
        self.refresh_lists()
        self.counts_changed.emit()
        self._show_banner("Removed photo folder and stopped any active indexing for it.")

    def _remove_doc_root(self) -> None:
        item = self._doc_list.currentItem()
        if item is None:
            return
        root_id = int(item.data(Qt.ItemDataRole.UserRole))
        self.container.doc_pipeline.remove_root(root_id)
        self.refresh_lists()
        self.counts_changed.emit()
        self._show_banner("Removed document folder and cleaned up its index entries.")

    def reconcile_all(self) -> None:
        if self._reconcile_worker is not None:
            return
        self._btn_resync.setEnabled(False)
        self._show_banner("Re-syncing Photo and Document folders in parallel...")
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
        self._show_banner("All folders are up to date.")
        self._emit_busy_state()

    def _on_reconcile_failed(self, err: str) -> None:
        self._reconcile_worker = None
        self._btn_resync.setEnabled(True)
        logger.error("Re-sync failed: %s", err)
        self.show_error(f"Re-sync failed: {err}")
        self._emit_busy_state()
