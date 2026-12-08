"""Floating Frosted-Glass Quick Launcher (Ctrl+Shift+F) with side-by-side Docs & Images default."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from qframelesswindow import AcrylicWindow

from sfs.container import SfsContainer
from sfs.core.types import SearchResult
from sfs.desktop.preview_popup import (
    PreviewPopup,
    copy_file_to_clipboard,
    open_file_default,
    reveal_in_explorer,
)
from sfs.desktop.workers import (
    IdleModelManager,
    SearchBundle,
    SearchMode,
    make_qt_search_thread,
    make_qt_thumb_thread,
)
from sfs.docs.types import DocSearchResult

_COLLAPSED_SIZE = QSize(720, 68)
_EXPANDED_SIZE = QSize(940, 552)

_LAUNCHER_QSS = """
QuickLauncherWindow, AcrylicWindow {
    background: transparent;
}
QWidget {
    font-family: "Segoe UI", sans-serif;
    background: transparent;
}
#GlassCard {
    background-color: rgba(250, 248, 255, 38);
    border: 1px solid rgba(255, 255, 255, 160);
    border-radius: 14px;
}
QLineEdit#SearchInput {
    background: transparent;
    border: none;
    color: #141324;
    font-size: 16px;
    font-weight: 500;
    selection-background-color: #DCD6FF;
}
QLabel#ReadyPill {
    border-radius: 9px;
    font-size: 11px;
    font-weight: 700;
    padding: 4px 9px;
}
QLabel#ReadyPill[state="loading"] {
    background-color: rgba(254, 243, 199, 215);
    border: 1px solid rgba(245, 158, 11, 140);
    color: #92400E;
}
QLabel#ReadyPill[state="ready"] {
    background-color: rgba(220, 252, 231, 215);
    border: 1px solid rgba(34, 197, 94, 140);
    color: #166534;
}
QLabel#ReadyPill[state="searching"] {
    background-color: rgba(235, 230, 255, 225);
    border: 1px solid rgba(110, 95, 240, 150);
    color: #4D3DD8;
}
QLabel#ReadyPill[state="error"] {
    background-color: rgba(254, 226, 226, 225);
    border: 1px solid rgba(220, 38, 38, 150);
    color: #991B1B;
}
QLabel#HotkeyPill {
    background-color: rgba(235, 232, 250, 200);
    border: 1px solid rgba(215, 210, 242, 210);
    border-radius: 8px;
    color: #5C5978;
    font-size: 11px;
    font-weight: 600;
    padding: 4px 8px;
}
QPushButton#ClearBtn {
    background: transparent;
    border: none;
    color: #7D7B96;
    font-size: 15px;
    font-weight: 600;
    border-radius: 12px;
}
QPushButton#ClearBtn:hover {
    background-color: rgba(226, 222, 246, 170);
    color: #2B2A40;
}
QFrame#HLine {
    background-color: rgba(222, 218, 242, 180);
    max-height: 1px;
    min-height: 1px;
}
QFrame#VDivider {
    background-color: rgba(220, 216, 240, 180);
    max-width: 1px;
    min-width: 1px;
}
QPushButton.filterPill {
    background-color: rgba(255, 255, 255, 190);
    border: 1px solid rgba(228, 224, 244, 200);
    border-radius: 14px;
    color: #4A4863;
    font-size: 12px;
    font-weight: 600;
    padding: 5px 12px;
}
QPushButton.filterPill:hover {
    background-color: rgba(239, 235, 255, 220);
}
QPushButton.filterPill[active="true"] {
    background-color: #E3DCFF;
    border-color: #B8AAFF;
    color: #4D3DD8;
}
QLabel#ColTitle {
    color: #595775;
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.4px;
    padding-left: 4px;
}
QLabel#MetaInfo {
    color: #777591;
    font-size: 11.5px;
}
QScrollArea {
    background: transparent;
    border: none;
}
QWidget#ScrollInner {
    background: transparent;
}
QFrame.resultRow {
    background-color: rgba(255, 255, 255, 145);
    border: 1px solid rgba(255, 255, 255, 185);
    border-radius: 12px;
}
QFrame.resultRow:hover {
    background-color: rgba(242, 239, 255, 205);
    border-color: #C7BCFF;
}
QLabel.rowTitle {
    color: #1A192D;
    font-size: 13px;
    font-weight: 600;
}
QLabel.rowSub {
    color: #67657F;
    font-size: 11.5px;
}
QLabel.badgePdf {
    background-color: #FEE8E8;
    color: #C53030;
    border-radius: 8px;
    font-size: 10px;
    font-weight: 700;
}
QLabel.badgeDoc {
    background-color: #E6F0FF;
    color: #2563EB;
    border-radius: 8px;
    font-size: 10px;
    font-weight: 700;
}
QLabel.badgeOcr {
    background-color: #EFEAFF;
    color: #634CE0;
    border-radius: 8px;
    font-size: 10px;
    font-weight: 700;
}
QPushButton.rowAct {
    background-color: rgba(255, 255, 255, 225);
    border: 1px solid #E3E0F2;
    border-radius: 8px;
    color: #32314A;
    font-size: 11px;
    font-weight: 600;
    padding: 4px 8px;
}
QPushButton.rowAct:hover {
    background-color: #EBE5FF;
    border-color: #BDB0FF;
    color: #4A3AD6;
}
QPushButton.footPill {
    background-color: rgba(255, 255, 255, 200);
    border: 1px solid rgba(226, 222, 244, 210);
    border-radius: 10px;
    color: #3E3C57;
    font-size: 11.5px;
    font-weight: 600;
    padding: 5px 11px;
}
QPushButton.footPill:hover {
    background-color: #EDE8FF;
    border-color: #C3B7FF;
}
"""


def _make_folder_badge_pixmap(size: int = 34) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor("#EAE5FF"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(0, 0, size, size, 10, 10)
    p.setBrush(QColor("#6E5FF0"))
    p.drawRoundedRect(7, 11, size - 14, size - 19, 3, 3)
    p.drawRoundedRect(7, 8, 10, 5, 2, 2)
    p.end()
    return pix


class QuickLauncherWindow(AcrylicWindow):
    """Frameless Windows 11 Acrylic floating Quick Launcher (collapsed pill <-> expanded card)."""

    open_folders_requested = Signal()

    def __init__(self, container: SfsContainer, idle_mgr: IdleModelManager) -> None:
        super().__init__(None)
        self.container = container
        self.idle_mgr = idle_mgr
        self._mode: SearchMode = "all"
        self._seq_id: int = 0
        self._expanded: bool = False
        self._engine_ready: bool = False
        self._thumb_cache: dict[str, QPixmap] = {}
        self._thumb_labels: dict[str, list[QLabel]] = {}

        # Hide qframelesswindow's default titlebar and keep floating above other apps
        self.titleBar.hide()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.updateFrameless()
        self.windowEffect.setAcrylicEffect(self.winId(), gradientColor="F4F2FF78")

        self.setStyleSheet(_LAUNCHER_QSS)
        self.resize(_COLLAPSED_SIZE)

        self._preview = PreviewPopup()

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(250)
        self._debounce.timeout.connect(self._dispatch_search)

        # Persistent worker threads (never GC'd, reuse SQLite conn, zero UI freeze)
        self._search_thread = make_qt_search_thread(container)
        self._search_thread.finished_search.connect(self._on_search_finished)
        self._search_thread.failed_search.connect(self._on_search_failed)
        self._search_thread.start()

        self._thumb_thread = make_qt_thumb_thread()
        self._thumb_thread.thumb_ready.connect(self._on_thumb_ready)
        self._thumb_thread.start()

        self._build_ui()
        self._center_upper_screen()

    def shutdown(self) -> None:
        self._debounce.stop()
        self._search_thread.stop()
        self._thumb_thread.stop()
        self._preview.shutdown()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._card = QFrame()
        self._card.setObjectName("GlassCard")
        outer.addWidget(self._card)

        root = QVBoxLayout(self._card)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)

        # --- TOP PILL SEARCH ROW ---
        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        badge = QLabel()
        badge.setPixmap(_make_folder_badge_pixmap(34))
        badge.setFixedSize(34, 34)
        top_row.addWidget(badge)

        self._input = QLineEdit()
        self._input.setObjectName("SearchInput")
        self._input.setPlaceholderText('Find anything... e.g. "electricity bill", "guy in a suit", "INV-88412"')
        self._input.textChanged.connect(self._on_text_changed)
        self._input.returnPressed.connect(self._dispatch_search)
        top_row.addWidget(self._input, 1)

        self._btn_clear = QPushButton("✕")
        self._btn_clear.setObjectName("ClearBtn")
        self._btn_clear.setFixedSize(26, 26)
        self._btn_clear.clicked.connect(self._clear_query)
        self._btn_clear.hide()
        top_row.addWidget(self._btn_clear)

        self._ready_pill = QLabel("● Loading Engine...")
        self._ready_pill.setObjectName("ReadyPill")
        self._ready_pill.setProperty("state", "loading")
        top_row.addWidget(self._ready_pill)

        self._hotkey_pill = QLabel("Ctrl + Shift + F")
        self._hotkey_pill.setObjectName("HotkeyPill")
        top_row.addWidget(self._hotkey_pill)
        root.addLayout(top_row)

        # --- EXPANDABLE BODY ---
        self._body = QWidget()
        body_lay = QVBoxLayout(self._body)
        body_lay.setContentsMargins(0, 2, 0, 0)
        body_lay.setSpacing(10)

        hline = QFrame()
        hline.setObjectName("HLine")
        body_lay.addWidget(hline)

        # Filter Pills Row
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self._filter_btns: dict[SearchMode, QPushButton] = {}
        tabs: list[tuple[SearchMode, str]] = [
            ("all", "All (Side-by-Side)"),
            ("documents", "Documents"),
            ("images", "Images"),
            ("ocr", "Text (OCR)"),
            ("pdf", "PDF"),
        ]
        for mode_key, label in tabs:
            btn = QPushButton(label)
            btn.setProperty("class", "filterPill")
            btn.setProperty("active", "true" if mode_key == "all" else "false")
            btn.clicked.connect(lambda _=False, m=mode_key: self._set_mode(m))
            self._filter_btns[mode_key] = btn
            filter_row.addWidget(btn)

        filter_row.addStretch(1)
        self._meta_lbl = QLabel("")
        self._meta_lbl.setObjectName("MetaInfo")
        filter_row.addWidget(self._meta_lbl)
        body_lay.addLayout(filter_row)

        # Results Area (Side-by-Side in "All" mode, or single full-width column when a tab is active)
        self._results_row = QHBoxLayout()
        self._results_row.setSpacing(12)

        # Left Column: Documents & OCR
        self._doc_col_widget = QWidget()
        doc_col = QVBoxLayout(self._doc_col_widget)
        doc_col.setContentsMargins(0, 0, 0, 0)
        doc_col.setSpacing(6)
        self._doc_col_title = QLabel("DOCUMENTS & OCR")
        self._doc_col_title.setObjectName("ColTitle")
        doc_col.addWidget(self._doc_col_title)
        self._doc_scroll, self._doc_list_lay = self._make_scroll_column()
        doc_col.addWidget(self._doc_scroll, 1)
        self._results_row.addWidget(self._doc_col_widget, 1)

        # Vertical Divider between Docs & Images
        self._vdivider = QFrame()
        self._vdivider.setObjectName("VDivider")
        self._results_row.addWidget(self._vdivider)

        # Right Column: Visual Images
        self._img_col_widget = QWidget()
        img_col = QVBoxLayout(self._img_col_widget)
        img_col.setContentsMargins(0, 0, 0, 0)
        img_col.setSpacing(6)
        self._img_col_title = QLabel("VISUAL IMAGES")
        self._img_col_title.setObjectName("ColTitle")
        img_col.addWidget(self._img_col_title)
        self._img_scroll, self._img_list_lay = self._make_scroll_column()
        img_col.addWidget(self._img_scroll, 1)
        self._results_row.addWidget(self._img_col_widget, 1)

        body_lay.addLayout(self._results_row, 1)

        # Bottom Action Footer
        foot_line = QFrame()
        foot_line.setObjectName("HLine")
        body_lay.addWidget(foot_line)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        btn_folders = QPushButton("📁 Manage Folders...")
        btn_folders.setProperty("class", "footPill")
        btn_folders.clicked.connect(self.open_folders_requested.emit)
        foot.addWidget(btn_folders)

        self._toast_lbl = QLabel("Tip: Click Copy to paste the actual file directly into WhatsApp, Gmail, or Drive")
        self._toast_lbl.setObjectName("MetaInfo")
        foot.addWidget(self._toast_lbl, 1)

        hint_lbl = QLabel("Esc Close")
        hint_lbl.setObjectName("MetaInfo")
        foot.addWidget(hint_lbl)
        body_lay.addLayout(foot)

        self._body.hide()
        root.addWidget(self._body, 1)

    @staticmethod
    def _make_scroll_column() -> tuple[QScrollArea, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        scroll.viewport().setStyleSheet("background: transparent;")
        inner = QWidget()
        inner.setObjectName("ScrollInner")
        inner.setAutoFillBackground(False)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(2, 2, 6, 2)
        lay.setSpacing(7)
        lay.addStretch(1)
        scroll.setWidget(inner)
        return scroll, lay

    def set_engine_ready(self, ready: bool) -> None:
        self._engine_ready = ready
        self._update_ready_pill("ready" if ready else "loading")

    def set_engine_error(self, message: str) -> None:
        self._engine_ready = False
        self._ready_pill.setToolTip(message)
        self._meta_lbl.setText(message)
        self._update_ready_pill("error")

    def show_background_error(self, message: str) -> None:
        self._ready_pill.setToolTip(message)
        self._meta_lbl.setText(message)

    def _update_ready_pill(self, state: str) -> None:
        if state == "loading":
            self._ready_pill.setText("● Loading Engine...")
        elif state == "searching":
            self._ready_pill.setText("● Searching...")
        elif state == "error":
            self._ready_pill.setText("● Error")
        else:
            self._ready_pill.setText("● Ready")
        self._ready_pill.setProperty("state", state)
        self._ready_pill.style().unpolish(self._ready_pill)
        self._ready_pill.style().polish(self._ready_pill)

    def _center_upper_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + int(geo.height() * 0.14)
        self.move(x, y)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self.windowEffect.setAcrylicEffect(self.winId(), gradientColor="F4F2FF78")

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            if self._preview.isVisible():
                self._preview.hide()
            else:
                self.hide_launcher()
            return
        super().keyPressEvent(event)

    def toggle_launcher(self) -> None:
        if self.isVisible():
            self.hide_launcher()
        else:
            self.show_launcher()

    def show_launcher(self) -> None:
        self.idle_mgr.touch()
        self._set_expanded(bool(self._input.text().strip()))
        self._center_upper_screen()
        self.show()
        self.raise_()
        self.activateWindow()
        self._input.setFocus()
        self._input.selectAll()
        self.refresh_counts_meta()

    def hide_launcher(self) -> None:
        self._preview.hide()
        self.hide()

    def refresh_counts_meta(self) -> None:
        st = self.container.pipeline.get_status()
        dst = self.container.doc_pipeline.get_status()
        self._meta_lbl.setText(f"{dst.total_docs} docs • {st.total_indexed_files} photos")

    def _set_expanded(self, expanded: bool) -> None:
        if self._expanded == expanded:
            return
        self._expanded = expanded
        self._body.setVisible(expanded)
        self._hotkey_pill.setVisible(not expanded)
        target = _EXPANDED_SIZE if expanded else _COLLAPSED_SIZE
        old_center_x = self.x() + self.width() // 2
        self.resize(target)
        self.move(max(10, old_center_x - target.width() // 2), self.y())

    def _clear_query(self) -> None:
        self._input.clear()
        self._preview.hide()
        self._set_expanded(False)
        self._input.setFocus()

    def _on_text_changed(self, text: str) -> None:
        has_text = bool(text.strip())
        self._btn_clear.setVisible(has_text)
        if not has_text:
            self._debounce.stop()
            self._preview.hide()
            self._set_expanded(False)
            return
        self._set_expanded(True)
        self._debounce.start()

    def _set_mode(self, mode: SearchMode) -> None:
        self._mode = mode
        for key, btn in self._filter_btns.items():
            btn.setProperty("active", "true" if key == mode else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        # Immediately reflect column visibility so switching tabs feels instant
        show_docs = mode in ("all", "documents", "pdf", "ocr")
        show_imgs = mode in ("all", "images")
        self._doc_col_widget.setVisible(show_docs)
        self._img_col_widget.setVisible(show_imgs)
        self._vdivider.setVisible(show_docs and show_imgs)
        if self._input.text().strip():
            self._dispatch_search()

    def _dispatch_search(self) -> None:
        q = self._input.text().strip()
        if not q:
            return
        self.idle_mgr.touch()
        self._seq_id += 1
        seq = self._seq_id
        self._update_ready_pill("searching")
        self._meta_lbl.setText("Searching...")
        limit = 6 if self._mode == "all" else 12
        self._search_thread.submit(q, self._mode, seq, limit)

    @staticmethod
    def _clear_layout(lay: QVBoxLayout) -> None:
        while lay.count() > 1:
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _on_search_finished(self, bundle: SearchBundle) -> None:
        if bundle.seq_id != self._seq_id:
            return
        self._thumb_labels.clear()
        self._clear_layout(self._doc_list_lay)
        self._clear_layout(self._img_list_lay)

        show_docs = bundle.mode in ("all", "documents", "pdf", "ocr")
        show_imgs = bundle.mode in ("all", "images")

        self._doc_col_widget.setVisible(show_docs)
        self._img_col_widget.setVisible(show_imgs)
        self._vdivider.setVisible(show_docs and show_imgs)

        if show_docs:
            self._doc_col_title.setText(f"DOCUMENTS & OCR ({len(bundle.doc_results)})")
            if not bundle.doc_results:
                empty = QLabel("No matching documents yet.")
                empty.setObjectName("MetaInfo")
                self._doc_list_lay.insertWidget(0, empty)
            else:
                for hit in bundle.doc_results:
                    self._doc_list_lay.insertWidget(
                        self._doc_list_lay.count() - 1, self._make_doc_row(hit)
                    )

        if show_imgs:
            self._img_col_title.setText(f"VISUAL IMAGES ({len(bundle.image_results)})")
            if not bundle.image_results:
                empty = QLabel("No matching photos yet.")
                empty.setObjectName("MetaInfo")
                self._img_list_lay.insertWidget(0, empty)
            else:
                uncached_paths: list[str] = []
                for hit in bundle.image_results:
                    if hit.path not in self._thumb_cache:
                        uncached_paths.append(hit.path)
                    self._img_list_lay.insertWidget(
                        self._img_list_lay.count() - 1, self._make_image_row(hit)
                    )
                if uncached_paths:
                    self._thumb_thread.request_many(uncached_paths)

        total = len(bundle.doc_results) + len(bundle.image_results)
        self._meta_lbl.setText(f"{total} matches in {bundle.elapsed_ms:.0f} ms")
        self._update_ready_pill("ready")

    def _on_search_failed(self, seq_id: int, error: str) -> None:
        if seq_id != self._seq_id:
            return
        self.show_background_error(f"Search failed: {error}")
        self._update_ready_pill("error")

    def _position_preview_beside(self) -> None:
        screen = QGuiApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else None
        px = self.x() + self.width() + 12
        if geo and (px + self._preview.width() > geo.right()):
            px = max(geo.left() + 10, self.x() - self._preview.width() - 12)
        self._preview.move(px, self.y())

    def _copy_with_toast(self, path: str, filename: str) -> None:
        copy_file_to_clipboard(path)
        self._toast_lbl.setText(f"Copied {filename} — press Ctrl+V anywhere to paste the file")

    def _make_doc_row(self, hit: DocSearchResult) -> QFrame:
        row = QFrame()
        row.setProperty("class", "resultRow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)

        badge = QLabel("PDF" if hit.doc_type == "pdf" else ("OCR" if hit.doc_type == "image_ocr" else "DOC"))
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(36, 36)
        badge.setProperty(
            "class",
            "badgePdf" if hit.doc_type == "pdf" else ("badgeOcr" if hit.doc_type == "image_ocr" else "badgeDoc"),
        )
        lay.addWidget(badge)

        info = QVBoxLayout()
        info.setSpacing(2)
        title = QLabel(hit.filename)
        title.setProperty("class", "rowTitle")
        snip = hit.snippet.replace("\n", " ")[:78]
        sub = QLabel(f"p.{hit.page_num}/{hit.page_count} • {snip}")
        sub.setProperty("class", "rowSub")
        info.addWidget(title)
        info.addWidget(sub)
        lay.addLayout(info, 1)

        btn_prev = QPushButton("👁")
        btn_prev.setToolTip("QuickLook Preview")
        btn_prev.setProperty("class", "rowAct")
        btn_prev.clicked.connect(lambda _=False, h=hit: self._open_doc_preview(h))

        btn_open = QPushButton("Open")
        btn_open.setProperty("class", "rowAct")
        btn_open.clicked.connect(lambda _=False, p=hit.path: open_file_default(p))

        btn_exp = QPushButton("📁")
        btn_exp.setToolTip("Show in Explorer")
        btn_exp.setProperty("class", "rowAct")
        btn_exp.clicked.connect(lambda _=False, p=hit.path: reveal_in_explorer(p))

        btn_copy = QPushButton("Copy")
        btn_copy.setToolTip("Copy actual file to clipboard")
        btn_copy.setProperty("class", "rowAct")
        btn_copy.clicked.connect(lambda _=False, p=hit.path, fn=hit.filename: self._copy_with_toast(p, fn))

        lay.addWidget(btn_prev)
        lay.addWidget(btn_open)
        lay.addWidget(btn_exp)
        lay.addWidget(btn_copy)
        return row

    def _get_placeholder_thumb(self) -> QPixmap:
        pix = QPixmap(42, 42)
        pix.fill(QColor("#EAE6FA"))
        return pix

    def _on_thumb_ready(self, path: str, raw_png: bytes) -> None:
        p = QPixmap()
        if not p.loadFromData(raw_png, "PNG"):
            return
        scaled = p.scaled(
            42,
            42,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._thumb_cache[path] = scaled
        for lbl in self._thumb_labels.get(path, []):
            try:
                lbl.setPixmap(scaled)
            except RuntimeError:
                pass

    def _make_image_row(self, hit: SearchResult) -> QFrame:
        row = QFrame()
        row.setProperty("class", "resultRow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)

        thumb = QLabel()
        thumb.setFixedSize(42, 42)
        cached = self._thumb_cache.get(hit.path)
        thumb.setPixmap(cached if cached is not None else self._get_placeholder_thumb())
        if cached is None:
            self._thumb_labels.setdefault(hit.path, []).append(thumb)
        lay.addWidget(thumb)

        info = QVBoxLayout()
        info.setSpacing(2)
        title = QLabel(hit.filename)
        title.setProperty("class", "rowTitle")
        parent_name = Path(hit.path).parent.name
        sub = QLabel(f"{parent_name} • score {hit.similarity:.2f}")
        sub.setProperty("class", "rowSub")
        info.addWidget(title)
        info.addWidget(sub)
        lay.addLayout(info, 1)

        btn_prev = QPushButton("👁")
        btn_prev.setToolTip("QuickLook Preview")
        btn_prev.setProperty("class", "rowAct")
        btn_prev.clicked.connect(lambda _=False, h=hit: self._open_image_preview(h))

        btn_open = QPushButton("Open")
        btn_open.setProperty("class", "rowAct")
        btn_open.clicked.connect(lambda _=False, p=hit.path: open_file_default(p))

        btn_exp = QPushButton("📁")
        btn_exp.setToolTip("Show in Explorer")
        btn_exp.setProperty("class", "rowAct")
        btn_exp.clicked.connect(lambda _=False, p=hit.path: reveal_in_explorer(p))

        btn_copy = QPushButton("Copy")
        btn_copy.setToolTip("Copy actual file to clipboard")
        btn_copy.setProperty("class", "rowAct")
        btn_copy.clicked.connect(lambda _=False, p=hit.path, fn=hit.filename: self._copy_with_toast(p, fn))

        lay.addWidget(btn_prev)
        lay.addWidget(btn_open)
        lay.addWidget(btn_exp)
        lay.addWidget(btn_copy)
        return row

    def _open_doc_preview(self, hit: DocSearchResult) -> None:
        self._position_preview_beside()
        self._preview.show_document(self.container, hit)

    def _open_image_preview(self, hit: SearchResult) -> None:
        self._position_preview_beside()
        self._preview.show_image(hit.path, hit.filename, f"Visual match ({hit.similarity:.2f})")
