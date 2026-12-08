"""Home screen view matching the clean Windows File Explorer SmartVault reference."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from sfs.desktop.drag_drop import FolderDropZone
from sfs.desktop.theme import COLOR_ACCENT, make_glyph_icon

_DEFAULT_RECENT = [
    "medical form",
    "electricity bill",
    "mountain photos",
    "receipts",
]


class _ActionCard(QPushButton):
    def __init__(
        self,
        icon_kind: str,
        title: str,
        description: str,
        icon_color: str = COLOR_ACCENT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("class", "actionCard")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)
        self.setMinimumHeight(118)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_glyph_icon(icon_kind, color=icon_color, size=24).pixmap(24, 24))
        layout.addWidget(icon_lbl)

        title_lbl = QLabel(title)
        title_lbl.setProperty("class", "cardTitle")
        layout.addWidget(title_lbl)

        desc_lbl = QLabel(description)
        desc_lbl.setProperty("class", "cardDesc")
        desc_lbl.setWordWrap(True)
        layout.addWidget(desc_lbl)
        layout.addStretch(1)

class HomeView(QWidget):
    """Clean SmartVault Home screen with 4 action cards, recent searches, and quick folder drop zone."""

    # Signals keep this page independent: the main window handles navigation and app-wide actions.
    navigate_requested = Signal(str)
    search_requested = Signal(str)
    folders_dropped_on_home = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._recent_queries: list[str] = list(_DEFAULT_RECENT)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # Put the page content inside a scroll area so it still fits in a shorter window.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._page_scroll = scroll
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)

        layout = QVBoxLayout(body)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(22)

        # Header
        hdr = QVBoxLayout()
        hdr.setSpacing(4)
        title = QLabel("Welcome to SmartVault")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Find, retrieve and organize your files using semantics and OCR.")
        subtitle.setObjectName("PageSubtitle")
        hdr.addWidget(title)
        hdr.addWidget(subtitle)
        layout.addLayout(hdr)

        # 4 Action Cards
        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)

        card_find = _ActionCard(
            "find",
            "Find Files",
            "Search by meaning, text or content",
            icon_color="#1A73E8",
        )
        card_find.clicked.connect(lambda _checked=False: self.navigate_requested.emit("find"))

        card_sort = _ActionCard(
            "organize",
            "Smart Sort",
            "Organize files using natural language",
            icon_color="#2563EB",
        )
        card_sort.clicked.connect(lambda _checked=False: self.navigate_requested.emit("organize"))

        card_ocr = _ActionCard(
            "ocr",
            "Documents",
            "Find text inside PDFs, notes and scans",
            icon_color="#0284C7",
        )
        card_ocr.clicked.connect(lambda _checked=False: self.navigate_requested.emit("docs"))

        card_col = _ActionCard(
            "collections",
            "Collections",
            "Group related photos automatically",
            icon_color="#D97706",
        )
        card_col.clicked.connect(lambda _checked=False: self.navigate_requested.emit("collections"))

        for card in (card_find, card_sort, card_ocr, card_col):
            cards_row.addWidget(card, 1)
        layout.addLayout(cards_row)

        # Recent Searches (dedicated horizontal scroll strip so the main Home page never scrolls sideways)
        recent_wrap = QVBoxLayout()
        recent_wrap.setSpacing(8)
        recent_hdr = QLabel("Recent Searches")
        recent_hdr.setObjectName("SectionHeading")
        recent_wrap.addWidget(recent_hdr)

        self._recent_scroll = QScrollArea()
        self._recent_scroll.setWidgetResizable(True)
        self._recent_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._recent_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._recent_scroll.setFixedHeight(48)

        chips_host = QWidget()
        self._chips_row = QHBoxLayout(chips_host)
        self._chips_row.setContentsMargins(0, 2, 0, 2)
        self._chips_row.setSpacing(8)
        self._recent_scroll.setWidget(chips_host)
        recent_wrap.addWidget(self._recent_scroll)
        self._rebuild_recent_chips()
        layout.addLayout(recent_wrap)

        # Quick Drag-and-Drop Strip
        drop_wrap = QVBoxLayout()
        drop_wrap.setSpacing(8)
        drop_hdr = QLabel("Quick Index — Drag & Drop Folders")
        drop_hdr.setObjectName("SectionHeading")
        drop_wrap.addWidget(drop_hdr)

        self._drop_zone = FolderDropZone(
            "Drop one or more folders from Windows Explorer here to watch & index",
            "Images are indexed for Visual Search and documents for OCR & text automatically in parallel.",
        )
        self._drop_zone.folders_dropped.connect(self.folders_dropped_on_home.emit)
        drop_wrap.addWidget(self._drop_zone)
        layout.addLayout(drop_wrap)

        layout.addStretch(1)

    def record_search(self, query: str) -> None:
        q = " ".join(query.strip().split())
        if not q:
            return
        ql = q.lower()
        # Collapse progressive typing prefixes so live debounced search doesn't spam half-typed chips
        if self._recent_queries:
            top_l = self._recent_queries[0].lower()
            if ql.startswith(top_l) or top_l.startswith(ql):
                self._recent_queries[0] = q
                self._rebuild_recent_chips()
                return
        self._recent_queries = [x for x in self._recent_queries if x.lower() != ql]
        self._recent_queries.insert(0, q)
        self._recent_queries = self._recent_queries[:6]
        self._rebuild_recent_chips()

    def _rebuild_recent_chips(self) -> None:
        while self._chips_row.count():
            item = self._chips_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        for q in self._recent_queries:
            btn = QPushButton(q)
            btn.setProperty("class", "chipBtn")
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.clicked.connect(lambda _checked=False, text=q: self.search_requested.emit(text))
            self._chips_row.addWidget(btn)
        self._chips_row.addStretch(1)
