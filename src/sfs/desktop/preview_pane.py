"""Embedded Windows File Explorer-style Visual Preview Pane (PDF page stepper, Zoom, Details, OCR Text, Drag-OUT)."""

from __future__ import annotations

from datetime import datetime
import logging
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QCursor, QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sfs.container import SfsContainer
from sfs.core.types import SearchResult
from sfs.desktop.drag_drop import start_file_drag
from sfs.desktop.preview_popup import (
    copy_file_to_clipboard,
    open_file_default,
    reveal_in_explorer,
)
from sfs.desktop.workers import make_qt_preview_thread
from sfs.docs.types import DocSearchResult

logger = logging.getLogger(__name__)


def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def _format_full_mtime(mtime_ns: int) -> str:
    if not mtime_ns:
        return "—"
    try:
        dt = datetime.fromtimestamp(mtime_ns / 1_000_000_000)
        return dt.strftime("%d %b %Y, %I:%M %p")
    except Exception:
        return "—"


class _DraggableHeader(QFrame):
    """Preview header bar that lets the user drag the previewed file straight into any Windows app."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PreviewHeader")
        self._file_path: str = ""
        self._drag_start: QPoint | None = None
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        self.setToolTip("Drag this header to attach or drop the file into WhatsApp, Gmail, or Explorer")

    def set_file_path(self, path: str) -> None:
        self._file_path = path

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._file_path:
            self._drag_start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            self._drag_start is not None
            and self._file_path
            and (event.buttons() & Qt.MouseButton.LeftButton)
            and (event.position().toPoint() - self._drag_start).manhattanLength()
            >= QApplication.startDragDistance()
        ):
            self._drag_start = None
            start_file_drag(self, self._file_path)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_start = None
        super().mouseReleaseEvent(event)


class PreviewPane(QFrame):
    """Collapsible right-side preview pane supporting visual PDF pages, photos, details, and OCR text."""

    closed = Signal()
    file_copied = Signal(str)

    def __init__(self, container: SfsContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self.setObjectName("PreviewPane")
        self.setMinimumWidth(340)

        self._current_path: str = ""
        self._current_kind: str = ""  # "pdf" | "image" | "text"
        self._current_page: int = 1
        self._page_count: int = 1
        self._zoom: float = 1.0  # 1.0 = Fit width; >0 custom scale
        self._fit_mode: bool = True
        self._raw_pixmap: QPixmap | None = None
        self._seq_id: int = 0

        self._preview_thread = make_qt_preview_thread()
        self._preview_thread.preview_ready.connect(self._on_preview_ready)
        self._preview_thread.preview_failed.connect(self._on_preview_failed)
        self._preview_thread.start()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Draggable Header ---
        self._header = _DraggableHeader()
        h_lay = QHBoxLayout(self._header)
        h_lay.setContentsMargins(14, 10, 10, 10)
        h_lay.setSpacing(8)

        self._badge = QLabel("FILE")
        self._badge.setProperty("class", "typeBadge")
        self._badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._badge.setFixedWidth(44)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self._title_lbl = QLabel("Preview")
        self._title_lbl.setProperty("class", "resultTitle")
        self._sub_lbl = QLabel("Drag header to attach to any app")
        self._sub_lbl.setProperty("class", "resultMeta")
        title_col.addWidget(self._title_lbl)
        title_col.addWidget(self._sub_lbl)

        btn_close = QPushButton("✕")
        btn_close.setProperty("class", "topIconBtn")
        btn_close.setToolTip("Close preview (Esc)")
        btn_close.clicked.connect(self.close_pane)

        h_lay.addWidget(self._badge)
        h_lay.addLayout(title_col, 1)
        h_lay.addWidget(btn_close)
        root.addWidget(self._header)

        # --- Toolbar (Page stepper + Zoom + Actions) ---
        toolbar = QFrame()
        toolbar.setObjectName("PreviewToolbar")
        tb_lay = QHBoxLayout(toolbar)
        tb_lay.setContentsMargins(10, 6, 10, 6)
        tb_lay.setSpacing(6)

        self._btn_prev = QPushButton("◀")
        self._btn_prev.setProperty("class", "rowActionBtn")
        self._btn_prev.setFixedWidth(30)
        self._btn_prev.clicked.connect(self._prev_page)

        self._page_lbl = QLabel("1 / 1")
        self._page_lbl.setProperty("class", "resultMeta")
        self._page_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._page_lbl.setMinimumWidth(46)

        self._btn_next = QPushButton("▶")
        self._btn_next.setProperty("class", "rowActionBtn")
        self._btn_next.setFixedWidth(30)
        self._btn_next.clicked.connect(self._next_page)

        self._btn_zoom_out = QPushButton("−")
        self._btn_zoom_out.setProperty("class", "rowActionBtn")
        self._btn_zoom_out.setFixedWidth(28)
        self._btn_zoom_out.clicked.connect(self._zoom_out)

        self._zoom_lbl = QLabel("Fit")
        self._zoom_lbl.setProperty("class", "resultMeta")
        self._zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._zoom_lbl.setMinimumWidth(38)

        self._btn_zoom_in = QPushButton("+")
        self._btn_zoom_in.setProperty("class", "rowActionBtn")
        self._btn_zoom_in.setFixedWidth(28)
        self._btn_zoom_in.clicked.connect(self._zoom_in)

        self._btn_fit = QPushButton("Fit")
        self._btn_fit.setProperty("class", "rowActionBtn")
        self._btn_fit.clicked.connect(self._zoom_fit)

        tb_lay.addWidget(self._btn_prev)
        tb_lay.addWidget(self._page_lbl)
        tb_lay.addWidget(self._btn_next)
        tb_lay.addWidget(self._btn_zoom_out)
        tb_lay.addWidget(self._zoom_lbl)
        tb_lay.addWidget(self._btn_zoom_in)
        tb_lay.addWidget(self._btn_fit)
        tb_lay.addStretch(1)

        btn_open = QPushButton("Open")
        btn_open.setProperty("class", "rowActionBtn")
        btn_open.clicked.connect(lambda: self._current_path and open_file_default(self._current_path))

        btn_exp = QPushButton("Explorer")
        btn_exp.setProperty("class", "rowActionBtn")
        btn_exp.clicked.connect(lambda: self._current_path and reveal_in_explorer(self._current_path))

        btn_copy = QPushButton("Copy")
        btn_copy.setProperty("class", "rowActionBtn")
        btn_copy.clicked.connect(self._copy_current)

        tb_lay.addWidget(btn_open)
        tb_lay.addWidget(btn_exp)
        tb_lay.addWidget(btn_copy)
        root.addWidget(toolbar)

        # --- Tab Bar (Preview | Details | Text (OCR)) ---
        tabs_row = QHBoxLayout()
        tabs_row.setContentsMargins(12, 4, 12, 0)
        tabs_row.setSpacing(4)

        self._tab_preview = QPushButton("Preview")
        self._tab_details = QPushButton("Details")
        self._tab_text = QPushButton("Text (OCR)")
        for key, btn in (
            ("preview", self._tab_preview),
            ("details", self._tab_details),
            ("text", self._tab_text),
        ):
            btn.setProperty("class", "previewTabBtn")
            btn.setProperty("active", key == "preview")
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.clicked.connect(lambda _checked=False, k=key: self.set_active_tab(k))
            tabs_row.addWidget(btn)
        tabs_row.addStretch(1)
        root.addLayout(tabs_row)

        # --- Tab Content Stack ---
        self._stack = QStackedWidget()
        root.addWidget(self._stack, 1)

        # Tab 0: Visual Canvas (PDF/Image) or Text Preview
        visual_page = QWidget()
        v_lay = QVBoxLayout(visual_page)
        v_lay.setContentsMargins(12, 10, 12, 12)
        v_lay.setSpacing(8)

        self._error_lbl = QLabel("")
        self._error_lbl.setObjectName("PreviewErrorBox")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()
        v_lay.addWidget(self._error_lbl)

        self._canvas_scroll = QScrollArea()
        self._canvas_scroll.setObjectName("PreviewCanvasScroll")
        self._canvas_scroll.setWidgetResizable(True)
        self._canvas_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._canvas_lbl = QLabel("Select a file to preview")
        self._canvas_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._canvas_lbl.setObjectName("MutedNote")
        self._canvas_scroll.setWidget(self._canvas_lbl)
        v_lay.addWidget(self._canvas_scroll, 1)

        self._inline_text = QPlainTextEdit()
        self._inline_text.setObjectName("PreviewTextView")
        self._inline_text.setReadOnly(True)
        self._inline_text.hide()
        v_lay.addWidget(self._inline_text, 1)
        self._stack.addWidget(visual_page)

        # Tab 1: Details Metadata
        details_page = QWidget()
        d_lay = QVBoxLayout(details_page)
        d_lay.setContentsMargins(16, 14, 16, 14)
        self._details_form = QFormLayout()
        self._details_form.setSpacing(10)
        self._det_fields: dict[str, QLabel] = {}
        for field_key, label_txt in (
            ("name", "File name"),
            ("type", "Type"),
            ("size", "Size"),
            ("pages", "Pages / OCR"),
            ("location", "Location"),
            ("modified", "Modified"),
        ):
            k_lbl = QLabel(label_txt)
            k_lbl.setProperty("class", "detailKey")
            v_lbl = QLabel("—")
            v_lbl.setProperty("class", "detailVal")
            v_lbl.setWordWrap(True)
            v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._details_form.addRow(k_lbl, v_lbl)
            self._det_fields[field_key] = v_lbl
        d_lay.addLayout(self._details_form)
        d_lay.addStretch(1)
        self._stack.addWidget(details_page)

        # Tab 2: Full Extracted / OCR Text
        text_page = QWidget()
        t_lay = QVBoxLayout(text_page)
        t_lay.setContentsMargins(12, 10, 12, 12)
        self._ocr_text_edit = QPlainTextEdit()
        self._ocr_text_edit.setObjectName("PreviewTextView")
        self._ocr_text_edit.setReadOnly(True)
        t_lay.addWidget(self._ocr_text_edit, 1)
        self._stack.addWidget(text_page)

        self._sync_toolbar_controls()

    def set_active_tab(self, key: str) -> None:
        idx_map = {"preview": 0, "details": 1, "text": 2}
        self._stack.setCurrentIndex(idx_map.get(key, 0))
        for tab_key, btn in (
            ("preview", self._tab_preview),
            ("details", self._tab_details),
            ("text", self._tab_text),
        ):
            btn.setProperty("active", tab_key == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def load_item(self, file_path: str, payload: object) -> None:
        """Load either a DocSearchResult or a Visual SearchResult into the preview pane."""
        self._current_path = file_path
        self._header.set_file_path(file_path)
        self._raw_pixmap = None
        self._fit_mode = True
        self._zoom = 1.0
        self._error_lbl.hide()

        p = Path(file_path)
        filename = p.name
        self._title_lbl.setText(filename)
        self._sub_lbl.setText("Drag header to attach • " + str(p.parent))

        if isinstance(payload, DocSearchResult):
            detail = self.container.doc_repo.get_detail(payload.file_id)
            doc_type = payload.doc_type
            self._page_count = max(1, payload.page_count)
            self._current_page = max(1, min(payload.page_num, self._page_count))
            full_text = detail.full_text if detail is not None else (payload.snippet or "")

            self._tab_text.show()
            self._ocr_text_edit.setPlainText(full_text or "(No extracted text available)")
            self._populate_details(
                name=filename,
                kind_label=doc_type.upper(),
                size_bytes=payload.size_bytes,
                pages_label=f"{self._page_count} page(s) • {payload.ocr_pages} OCR"
                if doc_type == "pdf"
                else ("Scanned image (OCR)" if doc_type == "image_ocr" else "Digital text"),
                location=str(p.parent),
                mtime_ns=payload.mtime_ns,
            )

            if doc_type == "pdf":
                self._set_badge("PDF", "pdf")
                self._current_kind = "pdf"
                self._show_visual_canvas("Rendering PDF page...")
                self._request_async_render()
            elif doc_type == "image_ocr":
                self._set_badge("OCR", "ocr")
                self._current_kind = "image"
                self._show_visual_canvas("Loading scanned image...")
                self._request_async_render()
            else:
                self._set_badge("DOCX" if doc_type == "docx" else "TXT", "docx" if doc_type == "docx" else "text")
                self._current_kind = "text"
                self._canvas_scroll.hide()
                self._inline_text.setPlainText(full_text or "(Empty document)")
                self._inline_text.show()
        elif isinstance(payload, SearchResult):
            self._set_badge("IMG", "image")
            self._current_kind = "image"
            self._page_count = 1
            self._current_page = 1
            self._tab_text.hide()
            self._ocr_text_edit.clear()
            self._populate_details(
                name=filename,
                kind_label=f"Image ({p.suffix.lstrip('.').upper() or 'IMG'})",
                size_bytes=payload.size_bytes,
                pages_label="Visual Photo Library",
                location=str(p.parent),
                mtime_ns=payload.mtime_ns,
            )
            self._show_visual_canvas("Loading photo preview...")
            self._request_async_render()
        else:
            self._set_badge("FILE", "text")
            self._current_kind = "image"
            self._tab_text.hide()
            self._show_visual_canvas("Loading preview...")
            self._request_async_render()

        self.set_active_tab("preview")
        self._sync_toolbar_controls()
        self.show()

    def _set_badge(self, text: str, kind: str) -> None:
        self._badge.setText(text)
        self._badge.setProperty("kind", kind)
        self._badge.style().unpolish(self._badge)
        self._badge.style().polish(self._badge)

    def _populate_details(
        self,
        *,
        name: str,
        kind_label: str,
        size_bytes: int,
        pages_label: str,
        location: str,
        mtime_ns: int,
    ) -> None:
        self._det_fields["name"].setText(name)
        self._det_fields["type"].setText(kind_label)
        self._det_fields["size"].setText(_format_size(size_bytes))
        self._det_fields["pages"].setText(pages_label)
        self._det_fields["location"].setText(location)
        self._det_fields["modified"].setText(_format_full_mtime(mtime_ns))

    def _show_visual_canvas(self, loading_text: str) -> None:
        self._inline_text.hide()
        self._canvas_lbl.setPixmap(QPixmap())
        self._canvas_lbl.setText(loading_text)
        self._canvas_scroll.show()

    def _request_async_render(self) -> None:
        self._seq_id += 1
        kind = "pdf" if self._current_kind == "pdf" else "image"
        self._preview_thread.request_preview(
            self._seq_id, kind, self._current_path, page_num=self._current_page, scale=1.8
        )

    def _on_preview_ready(self, seq_id: int, png_bytes: bytes) -> None:
        if seq_id != self._seq_id:
            return
        pix = QPixmap()
        if not pix.loadFromData(png_bytes):
            self._on_preview_failed(seq_id, "Could not decode rendered preview image.")
            return
        self._error_lbl.hide()
        self._raw_pixmap = pix
        self._apply_pixmap_zoom()

    def _on_preview_failed(self, seq_id: int, error_msg: str) -> None:
        if seq_id != self._seq_id:
            return
        logger.error("Preview render failed for %s: %s", self._current_path, error_msg)
        self._raw_pixmap = None
        self._canvas_lbl.setPixmap(QPixmap())
        self._canvas_lbl.setText("")
        self._error_lbl.setText(f"Preview unavailable: {error_msg}")
        self._error_lbl.show()

    def _apply_pixmap_zoom(self) -> None:
        if self._raw_pixmap is None or self._raw_pixmap.isNull():
            return
        if self._fit_mode:
            avail_w = max(240, self._canvas_scroll.viewport().width() - 24)
            scaled = self._raw_pixmap.scaledToWidth(avail_w, Qt.TransformationMode.SmoothTransformation)
            self._zoom_lbl.setText("Fit")
        else:
            target_w = max(160, int(self._raw_pixmap.width() * self._zoom * 0.55))
            scaled = self._raw_pixmap.scaledToWidth(target_w, Qt.TransformationMode.SmoothTransformation)
            self._zoom_lbl.setText(f"{int(self._zoom * 100)}%")
        self._canvas_lbl.setText("")
        self._canvas_lbl.setPixmap(scaled)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._fit_mode and self._raw_pixmap is not None:
            self._apply_pixmap_zoom()

    def _sync_toolbar_controls(self) -> None:
        is_pdf = self._current_kind == "pdf"
        is_visual = self._current_kind in ("pdf", "image")
        for w in (self._btn_prev, self._page_lbl, self._btn_next):
            w.setVisible(is_pdf)
        self._page_lbl.setText(f"{self._current_page} / {self._page_count}")
        self._btn_prev.setEnabled(is_pdf and self._current_page > 1)
        self._btn_next.setEnabled(is_pdf and self._current_page < self._page_count)

        for w in (self._btn_zoom_out, self._zoom_lbl, self._btn_zoom_in, self._btn_fit):
            w.setVisible(is_visual)

    def _prev_page(self) -> None:
        if self._current_kind == "pdf" and self._current_page > 1:
            self._current_page -= 1
            self._sync_toolbar_controls()
            self._show_visual_canvas(f"Rendering page {self._current_page}...")
            self._request_async_render()

    def _next_page(self) -> None:
        if self._current_kind == "pdf" and self._current_page < self._page_count:
            self._current_page += 1
            self._sync_toolbar_controls()
            self._show_visual_canvas(f"Rendering page {self._current_page}...")
            self._request_async_render()

    def _zoom_in(self) -> None:
        self._fit_mode = False
        self._zoom = min(2.5, round(self._zoom + 0.25, 2))
        self._apply_pixmap_zoom()

    def _zoom_out(self) -> None:
        self._fit_mode = False
        self._zoom = max(0.5, round(self._zoom - 0.25, 2))
        self._apply_pixmap_zoom()

    def _zoom_fit(self) -> None:
        self._fit_mode = True
        self._zoom = 1.0
        self._apply_pixmap_zoom()

    def _copy_current(self) -> None:
        if self._current_path:
            copy_file_to_clipboard(self._current_path)
            self.file_copied.emit(Path(self._current_path).name)

    def close_pane(self) -> None:
        self.hide()
        self.closed.emit()

    def shutdown(self) -> None:
        self._preview_thread.stop()
