"""Reusable native Windows two-way Drag & Drop helpers (Drag IN folders, Drag OUT files)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QMimeData, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDrag, QDragEnterEvent, QDragLeaveEvent, QDropEvent, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from sfs.desktop.theme import COLOR_ACCENT, COLOR_ACCENT_SOFT, COLOR_TEXT


def extract_dropped_folders(mime: QMimeData | None) -> list[str]:
    """Return deduplicated local directory paths from a Qt drop payload."""
    if mime is None or not mime.hasUrls():
        return []
    folders: list[str] = []
    seen: set[str] = set()
    for url in mime.urls():
        if not url.isLocalFile():
            continue
        p = Path(url.toLocalFile())
        if p.is_dir():
            resolved = str(p.resolve())
            key = resolved.lower()
            if key not in seen:
                seen.add(key)
                folders.append(resolved)
    return folders


def build_file_mime_data(paths: Iterable[str | Path]) -> QMimeData:
    """Create a Windows-native QMimeData payload for dragging real files out to other apps."""
    mime = QMimeData()
    urls: list[QUrl] = []
    text_paths: list[str] = []
    for raw in paths:
        p = Path(raw)
        if p.exists():
            resolved = str(p.resolve())
            urls.append(QUrl.fromLocalFile(resolved))
            text_paths.append(resolved)
    if urls:
        mime.setUrls(urls)
        mime.setText("\n".join(text_paths))
    return mime


def _make_drag_badge(label_text: str) -> QPixmap:
    """Render a small crisp pill badge that follows the cursor during a file drag-out."""
    text = label_text if len(label_text) <= 34 else label_text[:31] + "..."
    width = max(130, min(260, len(text) * 7 + 32))
    height = 30
    pix = QPixmap(width, height)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor(COLOR_ACCENT_SOFT))
    p.setPen(QColor(COLOR_ACCENT))
    p.drawRoundedRect(1, 1, width - 2, height - 2, 8, 8)
    p.setPen(QColor(COLOR_TEXT))
    p.drawText(pix.rect().adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
    p.end()
    return pix


def start_file_drag(source: QWidget, file_path: str | Path) -> Qt.DropAction:
    """Start a native Windows Copy drag for a local file so it drops into Explorer, WhatsApp, Gmail, etc."""
    p = Path(file_path)
    if not p.exists():
        return Qt.DropAction.IgnoreAction
    drag = QDrag(source)
    drag.setMimeData(build_file_mime_data([p]))
    drag.setPixmap(_make_drag_badge(p.name))
    return drag.exec(Qt.DropAction.CopyAction)


class FolderDropZone(QFrame):
    """Clean dashed drop area that accepts folders dragged in from Windows Explorer."""

    folders_dropped = Signal(list)
    non_folder_dropped = Signal()

    def __init__(
        self,
        title: str,
        hint: str,
        *,
        compact: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("FolderDropZone")
        self.setAcceptDrops(True)
        self.setProperty("dragActive", False)

        layout = QVBoxLayout(self)
        if compact:
            layout.setContentsMargins(16, 12, 16, 12)
            layout.setSpacing(2)
        else:
            layout.setContentsMargins(18, 18, 18, 18)
            layout.setSpacing(4)

        self._title = QLabel(title)
        self._title.setObjectName("DropTitle")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._hint = QLabel(hint)
        self._hint.setObjectName("DropHint")
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setWordWrap(True)

        layout.addWidget(self._title)
        layout.addWidget(self._hint)

    def _set_drag_active(self, active: bool) -> None:
        if self.property("dragActive") != active:
            self.setProperty("dragActive", active)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData() and event.mimeData().hasUrls():
            self._set_drag_active(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._set_drag_active(False)
        folders = extract_dropped_folders(event.mimeData())
        if folders:
            event.acceptProposedAction()
            # Defer signal emission so dropEvent returns immediately to Windows Explorer (never blocks OLE DoDragDrop)
            QTimer.singleShot(0, lambda f=folders: self.folders_dropped.emit(f))
        else:
            event.ignore()
            QTimer.singleShot(0, self.non_folder_dropped.emit)
