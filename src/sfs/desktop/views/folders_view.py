"""Folders management view with strictly separated Photo and Document & OCR Drag-IN zones."""

from __future__ import annotations

from collections import deque
from typing import Literal

from PySide6.QtCore import Qt, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sfs.container import SfsContainer
from sfs.desktop.drag_drop import FolderDropZone
from sfs.desktop.workers import make_qt_index_worker, make_qt_reconcile_worker


class FoldersView(QWidget):
    """Manage Photo folders and Document/OCR folders separately with Drag-IN support."""

    counts_changed = Signal()
    busy_changed = Signal(bool, str)

    def __init__(self, container: SfsContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._pool = QThreadPool.globalInstance()
        self._queue: deque[tuple[str, Literal["photos", "docs"]]] = deque()
        self._active_worker = None
        self._active_kind: Literal["photos", "docs"] | None = None
        self._active_folder: str = ""
        self._reconcile_worker = None

        # Poll live counts & progress while indexing or re-syncing runs in background
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(400)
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
            "Photo folders and Document/OCR folders are indexed into separate libraries so results never mix."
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

        # Live status banner (hidden when idle)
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

        self._photo_drop = FolderDropZone(
            "Drag & drop photo folders here",
            "JPG, PNG, WEBP, HEIC — searched by visual meaning",
            compact=True,
        )
        self._photo_drop.folders_dropped.connect(lambda dirs: self.enqueue_folders(dirs, "photos"))
        self._photo_drop.non_folder_dropped.connect(
            lambda: self._show_banner("Please drop a folder (not an individual file) to add it to Photos.")
        )
        p_lay.addWidget(self._photo_drop)

        self._photo_list = QListWidget()
        self._photo_list.setProperty("class", "folderList")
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

        self._doc_drop = FolderDropZone(
            "Drag & drop document folders here",
            "PDF, DOCX, TXT, MD, CSV & scanned images (Windows OCR)",
            compact=True,
        )
        self._doc_drop.folders_dropped.connect(lambda dirs: self.enqueue_folders(dirs, "docs"))
        self._doc_drop.non_folder_dropped.connect(
            lambda: self._show_banner("Please drop a folder (not an individual file) to add it to Documents & OCR.")
        )
        d_lay.addWidget(self._doc_drop)

        self._doc_list = QListWidget()
        self._doc_list.setProperty("class", "folderList")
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

    def _show_banner(self, text: str) -> None:
        self._banner_text.setText(text)
        self._banner.setVisible(bool(text))

    def refresh_lists(self) -> None:
        self._photo_list.clear()
        for r in self.container.root_repo.list_roots():
            item = QListWidgetItem(r.path)
            item.setData(Qt.ItemDataRole.UserRole, r.id)
            self._photo_list.addItem(item)

        self._doc_list.clear()
        for r in self.container.doc_root_repo.list_roots():
            item = QListWidgetItem(r.path)
            item.setData(Qt.ItemDataRole.UserRole, r.id)
            self._doc_list.addItem(item)

        self._update_count_labels()

    def _update_count_labels(self) -> None:
        p_status = self.container.pipeline.get_status()
        d_status = self.container.doc_pipeline.get_status()

        photos = p_status.total_indexed_files
        if p_status.current_file or p_status.queued > 0:
            self._photo_count_lbl.setText(
                f"{photos} photo{'s' if photos != 1 else ''} • {p_status.processed} processed"
            )
        else:
            self._photo_count_lbl.setText(f"{photos} photo{'s' if photos != 1 else ''}")

        docs = d_status.total_docs
        chunks = d_status.total_chunks
        if d_status.indexing and d_status.total_to_index > 0:
            self._doc_count_lbl.setText(
                f"{docs} doc{'s' if docs != 1 else ''} • {chunks} chunks ({d_status.processed}/{d_status.total_to_index})"
            )
        else:
            self._doc_count_lbl.setText(
                f"{docs} doc{'s' if docs != 1 else ''} • {chunks} chunks"
            )

    def _poll_live_progress(self) -> None:
        self._update_count_labels()
        self.counts_changed.emit()
        if self._active_kind == "docs":
            d_status = self.container.doc_pipeline.get_status()
            if d_status.total_to_index > 0:
                self._show_banner(
                    f"Indexing Documents & OCR: {d_status.processed} / {d_status.total_to_index} files "
                    f"({d_status.total_docs} docs • {d_status.total_chunks} chunks)..."
                )
        elif self._active_kind == "photos":
            p_status = self.container.pipeline.get_status()
            self._show_banner(
                f"Indexing Photos: {p_status.processed} processed ({p_status.total_indexed_files} indexed)..."
            )

    def _pick_folder(self, kind: Literal["photos", "docs"]) -> None:
        title = "Select Photo Folder" if kind == "photos" else "Select Document & OCR Folder"
        folder = QFileDialog.getExistingDirectory(self, title)
        if folder:
            self.enqueue_folders([folder], kind)

    def enqueue_folders(self, folders: list[str], kind: Literal["photos", "docs"]) -> None:
        """Queue one or more folders for non-blocking background indexing."""
        for f in folders:
            self._queue.append((f, kind))
        if self._active_worker is None:
            self._start_next_queued()

    def _start_next_queued(self) -> None:
        if not self._queue:
            self._active_worker = None
            self._active_kind = None
            self._active_folder = ""
            if self._reconcile_worker is None:
                self._progress_timer.stop()
            self.busy_changed.emit(False, "Ready")
            return
        folder, kind = self._queue.popleft()
        self._active_kind = kind
        self._active_folder = folder
        label = "Photos" if kind == "photos" else "Documents & OCR"
        msg = f"Indexing {label}: {folder}..."
        self._show_banner(msg)
        self.busy_changed.emit(True, f"Indexing {label}...")
        if not self._progress_timer.isActive():
            self._progress_timer.start()

        worker = make_qt_index_worker(self.container, folder, kind)
        self._active_worker = worker
        worker.signals.finished.connect(self._on_index_done)
        worker.signals.failed.connect(self._on_index_failed)
        self._pool.start(worker)

    def _on_index_done(self, kind: str, summary: dict) -> None:
        self._active_worker = None
        self._active_kind = None
        self._active_folder = ""
        if kind == "photos":
            self.container.monitor.sync_roots()
            indexed = summary.get("indexed", 0)
            skipped = summary.get("skipped", 0)
            self._show_banner(f"Photo indexing complete — {indexed} new, {skipped} unchanged.")
        else:
            indexed = summary.get("indexed", 0)
            skipped = summary.get("skipped", 0)
            failed = summary.get("failed", 0)
            self._show_banner(
                f"Document & OCR indexing complete — {indexed} indexed, {skipped} unchanged, {failed} failed."
            )
        self.refresh_lists()
        self.counts_changed.emit()
        if self._queue:
            self._start_next_queued()
        else:
            if self._reconcile_worker is None:
                self._progress_timer.stop()
            self.busy_changed.emit(False, "Ready")

    def _on_index_failed(self, err: str) -> None:
        self._active_worker = None
        self._active_kind = None
        self._active_folder = ""
        self._show_banner(f"Indexing failed: {err}")
        if self._queue:
            self._start_next_queued()
        else:
            if self._reconcile_worker is None:
                self._progress_timer.stop()
            self.busy_changed.emit(False, "Ready")

    def _remove_photo_root(self) -> None:
        item = self._photo_list.currentItem()
        if item is None:
            return
        root_id = int(item.data(Qt.ItemDataRole.UserRole))
        self.container.root_repo.remove_root(root_id, purge_files=True)
        self.container.monitor.sync_roots()
        self.refresh_lists()
        self.counts_changed.emit()
        self._show_banner("Removed photo folder and cleaned up its index entries.")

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
        self._show_banner("Re-syncing all Photo and Document folders in the background...")
        self.busy_changed.emit(True, "Re-syncing...")
        if not self._progress_timer.isActive():
            self._progress_timer.start()
        worker = make_qt_reconcile_worker(self.container)
        self._reconcile_worker = worker
        worker.signals.finished.connect(self._on_reconcile_done)
        worker.signals.failed.connect(self._on_reconcile_failed)
        self._pool.start(worker)

    def _on_reconcile_done(self, _summary: dict) -> None:
        self._reconcile_worker = None
        if self._active_worker is None:
            self._progress_timer.stop()
        self._btn_resync.setEnabled(True)
        self.refresh_lists()
        self.counts_changed.emit()
        self._show_banner("All folders are up to date.")
        self.busy_changed.emit(False, "Ready")

    def _on_reconcile_failed(self, err: str) -> None:
        self._reconcile_worker = None
        if self._active_worker is None:
            self._progress_timer.stop()
        self._btn_resync.setEnabled(True)
        self._show_banner(f"Re-sync failed: {err}")
        self.busy_changed.emit(False, "Ready")
