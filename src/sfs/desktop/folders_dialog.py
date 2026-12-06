"""Clean native Folders Manager dialog for adding/removing Photo and Document folders separately."""

from __future__ import annotations

from PySide6.QtCore import QThreadPool, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from sfs.container import SfsContainer
from sfs.desktop.workers import make_qt_index_worker

_DIALOG_QSS = """
QDialog {
    background-color: #FAF9FE;
    color: #1A192B;
    font-family: "Segoe UI", sans-serif;
}
QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 700;
    color: #1A192B;
}
QLabel#StatusLbl {
    color: #5D4EE0;
    font-size: 12.5px;
    font-weight: 600;
}
QListWidget {
    background-color: #FFFFFF;
    border: 1px solid #E6E3F4;
    border-radius: 10px;
    padding: 6px;
    font-size: 12.5px;
    color: #2B2A40;
}
QPushButton {
    background-color: #FFFFFF;
    border: 1px solid #DFDCF0;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
    color: #2B2A40;
}
QPushButton:hover {
    background-color: #EFEAFF;
    border-color: #C7BCFF;
}
QPushButton#PrimaryBtn {
    background-color: #6E5FF0;
    border-color: #6E5FF0;
    color: #FFFFFF;
}
QPushButton#PrimaryBtn:hover {
    background-color: #5B4CE0;
}
"""


class FoldersDialog(QDialog):
    """Lets the user manage Photo folders and Document/OCR folders cleanly in two separate lists."""

    counts_changed = Signal()

    def __init__(self, container: SfsContainer, parent=None) -> None:
        super().__init__(parent)
        self.container = container
        self._pool = QThreadPool.globalInstance()
        self.setWindowTitle("NextGenFS — Indexed Folders")
        self.setMinimumSize(580, 480)
        self.setStyleSheet(_DIALOG_QSS)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self._status = QLabel("")
        self._status.setObjectName("StatusLbl")
        layout.addWidget(self._status)

        # --- Photo Folders ---
        photo_hdr = QHBoxLayout()
        lbl_p = QLabel("Photo Folders (Visual Search)")
        lbl_p.setObjectName("SectionTitle")
        btn_add_p = QPushButton("+ Add Photo Folder")
        btn_add_p.setObjectName("PrimaryBtn")
        btn_add_p.clicked.connect(lambda: self._pick_and_index("photos"))
        btn_rm_p = QPushButton("Remove Selected")
        btn_rm_p.clicked.connect(self._remove_photo_root)
        photo_hdr.addWidget(lbl_p)
        photo_hdr.addStretch(1)
        photo_hdr.addWidget(btn_rm_p)
        photo_hdr.addWidget(btn_add_p)
        layout.addLayout(photo_hdr)

        self._photo_list = QListWidget()
        layout.addWidget(self._photo_list, 1)

        # --- Document & OCR Folders ---
        doc_hdr = QHBoxLayout()
        lbl_d = QLabel("Document & OCR Folders (PDF, DOCX, Notes, Scans)")
        lbl_d.setObjectName("SectionTitle")
        btn_add_d = QPushButton("+ Add Document Folder")
        btn_add_d.setObjectName("PrimaryBtn")
        btn_add_d.clicked.connect(lambda: self._pick_and_index("docs"))
        btn_rm_d = QPushButton("Remove Selected")
        btn_rm_d.clicked.connect(self._remove_doc_root)
        doc_hdr.addWidget(lbl_d)
        doc_hdr.addStretch(1)
        doc_hdr.addWidget(btn_rm_d)
        doc_hdr.addWidget(btn_add_d)
        layout.addLayout(doc_hdr)

        self._doc_list = QListWidget()
        layout.addWidget(self._doc_list, 1)

        self.refresh_lists()

    def refresh_lists(self) -> None:
        self._photo_list.clear()
        for r in self.container.root_repo.list_roots():
            item = QListWidgetItem(r.path)
            item.setData(256, r.id)
            self._photo_list.addItem(item)

        self._doc_list.clear()
        for r in self.container.doc_root_repo.list_roots():
            item = QListWidgetItem(r.path)
            item.setData(256, r.id)
            self._doc_list.addItem(item)

        st = self.container.pipeline.get_status()
        dst = self.container.doc_pipeline.get_status()
        self._status.setText(
            f"Indexed: {st.total_indexed_files} photos  •  {dst.total_docs} documents ({dst.total_chunks} chunks)"
        )

    def _pick_and_index(self, kind: str) -> None:
        folder = QFileDialog.getExistingDirectory(self, f"Select {kind.title()} Folder")
        if not folder:
            return
        self._status.setText(f"Indexing {kind} in {folder}...")
        worker = make_qt_index_worker(self.container, folder, kind)  # type: ignore[arg-type]
        worker.signals.finished.connect(self._on_index_done)
        worker.signals.failed.connect(lambda msg: self._status.setText(f"Error: {msg}"))
        self._pool.start(worker)

    def _on_index_done(self, kind: str, summary: dict) -> None:
        self.refresh_lists()
        self._status.setText(
            f"Finished indexing {kind}: {summary.get('indexed', 0)} new, {summary.get('skipped', 0)} unchanged"
        )
        self.counts_changed.emit()

    def _remove_photo_root(self) -> None:
        item = self._photo_list.currentItem()
        if item is None:
            return
        self.container.root_repo.remove_root(int(item.data(256)))
        self.refresh_lists()
        self.counts_changed.emit()

    def _remove_doc_root(self) -> None:
        item = self._doc_list.currentItem()
        if item is None:
            return
        self.container.doc_pipeline.remove_root(int(item.data(256)))
        self.refresh_lists()
        self.counts_changed.emit()
