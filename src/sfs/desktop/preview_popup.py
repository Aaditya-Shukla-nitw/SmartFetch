"""Floating QuickLook Preview Popover (Photo + PDF page stepper + Text toggle) & native file clipboard."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Literal

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from qframelesswindow import AcrylicWindow

from sfs.container import SfsContainer
from sfs.desktop.workers import make_qt_preview_thread
from sfs.docs.types import DocSearchResult


def copy_file_to_clipboard(path: str) -> None:
    """Copy the actual file to Windows clipboard so Ctrl+V attaches/pastes it in WhatsApp/Gmail/Explorer."""
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(path)])
    mime.setText(path)
    QGuiApplication.clipboard().setMimeData(mime)


def open_file_default(path: str) -> None:
    if Path(path).is_file():
        os.startfile(path)  # type: ignore[attr-defined]


def reveal_in_explorer(path: str) -> None:
    if Path(path).is_file():
        subprocess.Popen(["explorer", "/select,", path])


_PREVIEW_QSS = """
PreviewPopup, AcrylicWindow {
    background: transparent;
}
#PreviewSurface {
    background-color: rgba(248, 247, 255, 45);
    border: 1px solid rgba(255, 255, 255, 165);
    border-radius: 14px;
}
QLabel#PreviewTitle {
    color: #1A192B;
    font-size: 13.5px;
    font-weight: 700;
}
QLabel#PreviewSub {
    color: #6B6A82;
    font-size: 11.5px;
}
QLabel#PreviewCanvas {
    background-color: rgba(240, 238, 250, 170);
    border: 1px solid rgba(226, 222, 244, 200);
    border-radius: 10px;
}
QPlainTextEdit#PreviewText {
    background-color: rgba(255, 255, 255, 220);
    border: 1px solid #E5E2F4;
    border-radius: 10px;
    color: #201F33;
    font-family: Consolas, "Segoe UI", monospace;
    font-size: 12px;
    padding: 8px;
}
QPushButton.pillBtn {
    background-color: rgba(255, 255, 255, 225);
    border: 1px solid #E2DFF2;
    border-radius: 9px;
    color: #2D2C42;
    font-size: 12px;
    font-weight: 600;
    padding: 5px 11px;
}
QPushButton.pillBtn:hover {
    background-color: #EFEAFF;
    border-color: #C9BFFF;
}
QPushButton.pillBtnPrimary {
    background-color: #6E5FF0;
    border: 1px solid #6E5FF0;
    border-radius: 9px;
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 600;
    padding: 5px 12px;
}
QPushButton.pillBtnPrimary:hover {
    background-color: #5D4EE0;
}
"""


class PreviewPopup(AcrylicWindow):
    """Frosted-glass QuickLook popover for inspecting Photos and PDF/OCR Documents."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.titleBar.hide()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.updateFrameless()
        self.windowEffect.setAcrylicEffect(self.winId(), gradientColor="F4F2FF82")
        self.setFixedSize(460, 540)
        self.setStyleSheet(_PREVIEW_QSS)

        self._current_path: str = ""
        self._doc_type: str = ""
        self._current_page: int = 1
        self._page_count: int = 1
        self._text_mode: bool = False
        self._full_text: str = ""
        self._preview_seq_id = 0
        self._preview_thread = make_qt_preview_thread()
        self._preview_thread.preview_ready.connect(self._on_preview_ready)
        self._preview_thread.preview_failed.connect(self._on_preview_failed)
        self._preview_thread.start()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self._surface = QFrame()
        self._surface.setObjectName("PreviewSurface")
        root.addWidget(self._surface)

        layout = QVBoxLayout(self._surface)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self._title = QLabel("Preview")
        self._title.setObjectName("PreviewTitle")
        self._sub = QLabel("")
        self._sub.setObjectName("PreviewSub")
        title_col.addWidget(self._title)
        title_col.addWidget(self._sub)
        hdr.addLayout(title_col, 1)

        self._btn_toggle_text = QPushButton("Text")
        self._btn_toggle_text.setProperty("class", "pillBtn")
        self._btn_toggle_text.clicked.connect(self._toggle_text_mode)
        self._btn_toggle_text.hide()
        hdr.addWidget(self._btn_toggle_text)

        btn_close = QPushButton("✕")
        btn_close.setProperty("class", "pillBtn")
        btn_close.setFixedWidth(30)
        btn_close.clicked.connect(self.hide)
        hdr.addWidget(btn_close)
        layout.addLayout(hdr)

        # Visual canvas (Photo or rendered PDF page)
        self._canvas = QLabel()
        self._canvas.setObjectName("PreviewCanvas")
        self._canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._canvas.setMinimumHeight(340)
        layout.addWidget(self._canvas, 1)

        # Text reader (for DOCX/TXT or Text toggle on PDF/OCR)
        self._text_view = QPlainTextEdit()
        self._text_view.setObjectName("PreviewText")
        self._text_view.setReadOnly(True)
        self._text_view.hide()
        layout.addWidget(self._text_view, 1)

        # PDF Page Stepper
        self._pager_row = QHBoxLayout()
        self._pager_row.setSpacing(8)
        self._btn_prev = QPushButton("◀ Prev")
        self._btn_prev.setProperty("class", "pillBtn")
        self._btn_prev.clicked.connect(lambda: self._step_page(-1))
        self._lbl_page = QLabel("Page 1 / 1")
        self._lbl_page.setObjectName("PreviewSub")
        self._lbl_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._btn_next = QPushButton("Next ▶")
        self._btn_next.setProperty("class", "pillBtn")
        self._btn_next.clicked.connect(lambda: self._step_page(1))
        self._pager_row.addStretch(1)
        self._pager_row.addWidget(self._btn_prev)
        self._pager_row.addWidget(self._lbl_page)
        self._pager_row.addWidget(self._btn_next)
        self._pager_row.addStretch(1)
        self._pager_wrap = QWidget()
        self._pager_wrap.setLayout(self._pager_row)
        self._pager_wrap.hide()
        layout.addWidget(self._pager_wrap)

        # Footer Actions
        foot = QHBoxLayout()
        foot.setSpacing(8)
        btn_open = QPushButton("Open")
        btn_open.setProperty("class", "pillBtnPrimary")
        btn_open.clicked.connect(lambda: open_file_default(self._current_path))
        btn_reveal = QPushButton("Show in Explorer")
        btn_reveal.setProperty("class", "pillBtn")
        btn_reveal.clicked.connect(lambda: reveal_in_explorer(self._current_path))
        btn_copy = QPushButton("Copy File")
        btn_copy.setProperty("class", "pillBtn")
        btn_copy.clicked.connect(self._copy_current)
        foot.addWidget(btn_open)
        foot.addWidget(btn_reveal)
        foot.addWidget(btn_copy)
        foot.addStretch(1)
        layout.addLayout(foot)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self.windowEffect.setAcrylicEffect(self.winId(), gradientColor="F4F2FF82")

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Space):
            self.hide()
            return
        super().keyPressEvent(event)

    def _copy_current(self) -> None:
        if self._current_path:
            copy_file_to_clipboard(self._current_path)
            self._sub.setText("Copied file to clipboard (Ctrl+V to paste)")

    def _set_pixmap_bytes(self, png_bytes: bytes) -> None:
        pix = QPixmap()
        if png_bytes and pix.loadFromData(png_bytes, "PNG"):
            scaled = pix.scaled(
                420,
                370,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._canvas.setPixmap(scaled)
        else:
            self._canvas.setText("Preview unavailable")

    def _request_preview(self, kind: Literal["pdf", "image"], page_num: int = 1) -> None:
        self._preview_seq_id += 1
        self._canvas.setPixmap(QPixmap())
        self._canvas.setText("Loading preview...")
        self._preview_thread.request_preview(
            self._preview_seq_id,
            kind,
            self._current_path,
            page_num=page_num,
            scale=1.5,
        )

    def _on_preview_ready(self, seq_id: int, page_num: int, png_bytes: bytes) -> None:
        if seq_id == self._preview_seq_id:
            if self._doc_type == "pdf":
                self._current_page = page_num
                self._lbl_page.setText(f"Page {page_num} / {self._page_count}")
            self._set_pixmap_bytes(png_bytes)

    def _on_preview_failed(self, seq_id: int, error: str) -> None:
        if seq_id == self._preview_seq_id:
            self._canvas.setPixmap(QPixmap())
            self._canvas.setText(f"Preview unavailable: {error}")

    def show_image(self, path: str, filename: str, subtitle: str = "") -> None:
        self._current_path = path
        self._doc_type = "photo"
        self._text_mode = False
        self._title.setText(filename)
        self._sub.setText(subtitle or path)
        self._btn_toggle_text.hide()
        self._pager_wrap.hide()
        self._text_view.hide()
        self._canvas.show()
        self._request_preview("image")
        self.show()
        self.raise_()

    def show_document(self, container: SfsContainer, hit: DocSearchResult) -> None:
        self._preview_seq_id += 1
        self._current_path = hit.path
        self._doc_type = hit.doc_type
        self._current_page = max(1, hit.page_num)
        self._page_count = max(1, hit.page_count)
        self._title.setText(hit.filename)
        self._sub.setText(f"{hit.doc_type.upper()} • Match on Page {hit.page_num} of {hit.page_count}")

        detail = container.doc_repo.get_detail(hit.file_id)
        self._full_text = detail.full_text if detail else hit.snippet
        self._text_view.setPlainText(self._full_text or "(No extracted text)")

        supports_visual = hit.doc_type in ("pdf", "image_ocr")
        self._text_mode = not supports_visual
        self._btn_toggle_text.setVisible(supports_visual)
        self._apply_doc_view()
        self.show()
        self.raise_()

    def _toggle_text_mode(self) -> None:
        self._text_mode = not self._text_mode
        self._apply_doc_view()

    def _step_page(self, delta: int) -> None:
        nxt = max(1, min(self._page_count, self._current_page + delta))
        if nxt != self._current_page:
            self._current_page = nxt
            self._apply_doc_view()

    def _apply_doc_view(self) -> None:
        self._btn_toggle_text.setText("Preview" if self._text_mode else "Text")
        if self._text_mode:
            self._preview_seq_id += 1
            self._canvas.hide()
            self._pager_wrap.hide()
            self._text_view.show()
            return

        self._text_view.hide()
        self._canvas.show()
        if self._doc_type == "pdf":
            self._pager_wrap.setVisible(self._page_count > 1)
            self._lbl_page.setText(f"Page {self._current_page} / {self._page_count}")
            self._btn_prev.setEnabled(self._current_page > 1)
            self._btn_next.setEnabled(self._current_page < self._page_count)
            self._request_preview("pdf", self._current_page)
        elif self._doc_type == "image_ocr":
            self._pager_wrap.hide()
            self._request_preview("image")

    def shutdown(self) -> None:
        self._preview_thread.stop()
