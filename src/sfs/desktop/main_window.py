"""Main resizable SmartVault Desktop Window (Windows File Explorer light palette)."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sfs.container import SfsContainer
from sfs.desktop.theme import (
    COLOR_ACCENT,
    COLOR_TEXT_SECONDARY,
    MAIN_WINDOW_QSS,
    make_app_icon,
    make_glyph_icon,
)
from sfs.desktop.views.find_view import FindView
from sfs.desktop.views.folders_view import FoldersView
from sfs.desktop.views.home_view import HomeView
from sfs.desktop.workers import IdleModelManager

_PAGE_TITLES: dict[str, str] = {
    "home": "Home",
    "find": "Find",
    "docs": "Documents & OCR",
    "images": "Images",
    "collections": "Collections",
    "folders": "Indexed Folders",
    "organize": "Organize",
}

_NAV_ITEMS: list[tuple[str, str, str] | None] = [
    ("home", "Home", "home"),
    ("find", "Find", "find"),
    ("docs", "Documents & OCR", "docs"),
    ("images", "Images", "images"),
    None,
    ("collections", "Collections", "collections"),
    ("folders", "Folders", "folders"),
    ("organize", "Organize", "organize"),
]


class _PhasePlaceholderView(QWidget):
    """Honest placeholder for views scheduled for upcoming phases."""

    def __init__(
        self,
        title: str,
        description: str,
        on_open_folders,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(36, 36, 36, 36)
        lay.setSpacing(12)
        lay.addStretch(1)

        card = QFrame()
        card.setProperty("class", "panelCard")
        card.setMaximumWidth(520)
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(24, 22, 24, 22)
        c_lay.setSpacing(10)

        t = QLabel(title)
        t.setObjectName("SectionHeading")
        d = QLabel(description)
        d.setObjectName("PageSubtitle")
        d.setWordWrap(True)

        btn = QPushButton("Open Indexed Folders")
        btn.setProperty("class", "primaryBtn")
        btn.setFixedWidth(180)
        btn.clicked.connect(on_open_folders)

        c_lay.addWidget(t)
        c_lay.addWidget(d)
        c_lay.addSpacing(4)
        c_lay.addWidget(btn)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(2)


class SmartVaultWindow(QMainWindow):
    """Standard resizable Windows desktop window for SmartVault (NextGenFS)."""

    def __init__(
        self,
        container: SfsContainer,
        idle_manager: IdleModelManager | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.container = container
        self.idle_manager = idle_manager
        self._engine_ready = False
        self._history: list[str] = []
        self._history_idx: int = -1
        self._nav_buttons: dict[str, tuple[QPushButton, str]] = {}
        self._page_widgets: dict[str, QWidget] = {}

        self.setWindowTitle("SmartVault — NextGenFS")
        self.setWindowIcon(make_app_icon())
        self.resize(1140, 740)
        self.setMinimumSize(880, 560)
        self.setStyleSheet(MAIN_WINDOW_QSS)

        central = QWidget()
        central.setObjectName("MainCentral")
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # --- Left Sidebar ---
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(218)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(12, 14, 12, 14)
        sb_lay.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 2, 6, 10)
        brand_row.setSpacing(8)
        brand_icon = QLabel()
        brand_icon.setPixmap(make_app_icon().pixmap(22, 22))
        brand_title = QLabel("SmartVault")
        brand_title.setObjectName("BrandTitle")
        brand_row.addWidget(brand_icon)
        brand_row.addWidget(brand_title)
        brand_row.addStretch(1)
        sb_lay.addLayout(brand_row)

        for item in _NAV_ITEMS:
            if item is None:
                div = QFrame()
                div.setObjectName("SidebarDivider")
                sb_lay.addSpacing(6)
                sb_lay.addWidget(div)
                sb_lay.addSpacing(6)
                continue
            key, label, icon_kind = item
            btn = QPushButton(f"  {label}")
            btn.setProperty("class", "navBtn")
            btn.setProperty("active", False)
            btn.setIcon(make_glyph_icon(icon_kind, color=COLOR_TEXT_SECONDARY, size=16))
            btn.setIconSize(QSize(16, 16))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, k=key: self.navigate_to(k))
            sb_lay.addWidget(btn)
            self._nav_buttons[key] = (btn, icon_kind)

        sb_lay.addStretch(1)

        # Live indexed library meter at bottom of sidebar
        meter = QFrame()
        meter.setObjectName("SidebarMeter")
        m_lay = QVBoxLayout(meter)
        m_lay.setContentsMargins(12, 10, 12, 10)
        m_lay.setSpacing(2)
        m_title = QLabel("INDEXED LIBRARY")
        m_title.setObjectName("MeterTitle")
        self._meter_counts = QLabel("0 photos • 0 docs")
        self._meter_counts.setObjectName("MeterCounts")
        m_lay.addWidget(m_title)
        m_lay.addWidget(self._meter_counts)
        sb_lay.addWidget(meter)

        root_layout.addWidget(sidebar)

        # --- Right Main Column (Top Bar + Stacked Views) ---
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(54)
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(16, 8, 16, 8)
        tb_lay.setSpacing(8)

        self._btn_back = QPushButton("←")
        self._btn_back.setProperty("class", "topIconBtn")
        self._btn_back.setToolTip("Back (Alt+Left)")
        self._btn_back.clicked.connect(self.go_back)

        self._btn_fwd = QPushButton("→")
        self._btn_fwd.setProperty("class", "topIconBtn")
        self._btn_fwd.setToolTip("Forward (Alt+Right)")
        self._btn_fwd.clicked.connect(self.go_forward)

        crumb_box = QFrame()
        crumb_box.setObjectName("BreadcrumbBox")
        c_lay = QHBoxLayout(crumb_box)
        c_lay.setContentsMargins(12, 4, 12, 4)
        self._crumb_lbl = QLabel("Home")
        self._crumb_lbl.setObjectName("BreadcrumbText")
        c_lay.addWidget(self._crumb_lbl)

        self._top_search = QLineEdit()
        self._top_search.setObjectName("TopSearchInput")
        self._top_search.setPlaceholderText("Find anything...   (Ctrl+K)")
        self._top_search.setMaximumWidth(320)
        self._top_search.setMinimumWidth(220)
        self._top_search.returnPressed.connect(self._on_top_search_enter)

        self._status_pill = QLabel("Warming up...")
        self._status_pill.setObjectName("StatusPill")
        self._status_pill.setProperty("state", "loading")

        tb_lay.addWidget(self._btn_back)
        tb_lay.addWidget(self._btn_fwd)
        tb_lay.addWidget(crumb_box, 1)
        tb_lay.addWidget(self._top_search)
        tb_lay.addWidget(self._status_pill)
        right_col.addWidget(top_bar)

        # Stacked content area
        self._stack = QStackedWidget()
        right_col.addWidget(self._stack, 1)
        root_layout.addLayout(right_col, 1)

        # Phase 1 active views
        self.home_view = HomeView()
        self.home_view.navigate_requested.connect(self.navigate_to)
        self.home_view.search_requested.connect(self._on_search_requested)
        self.home_view.folders_dropped_on_home.connect(self._on_folders_dropped_on_home)

        self.folders_view = FoldersView(self.container)
        self.folders_view.counts_changed.connect(self.refresh_counts)
        self.folders_view.busy_changed.connect(self._on_busy_changed)

        self.find_view = FindView(self.container, self.idle_manager)
        self.find_view.query_submitted.connect(self._on_find_query_submitted)
        self.find_view.search_busy_changed.connect(self._on_busy_changed)

        self._register_page("home", self.home_view)
        self._register_page("folders", self.folders_view)
        self._register_page("find", self.find_view)
        # Documents & OCR and Images share FindView configured to their strict isolated mode
        self._page_widgets["docs"] = self.find_view
        self._page_widgets["images"] = self.find_view
        self._register_page(
            "collections",
            _PhasePlaceholderView(
                "Collections — Coming in Phase 4",
                "Browse, create, and manage saved visual photo Collections in Phase 4.",
                lambda: self.navigate_to("folders"),
            ),
        )
        self._register_page(
            "organize",
            _PhasePlaceholderView(
                "Smart Sort (Organize) — Upcoming Phase",
                "Privacy-first natural-language folder organization (with Dry-Run Preview & Undo History) will plug directly into this screen.",
                lambda: self.navigate_to("folders"),
            ),
        )

        # Keyboard shortcuts
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._focus_search)
        QShortcut(QKeySequence("Alt+Left"), self, activated=self.go_back)
        QShortcut(QKeySequence("Alt+Right"), self, activated=self.go_forward)

        self.navigate_to("home")
        self.refresh_counts()

    def _register_page(self, key: str, widget: QWidget) -> None:
        self._page_widgets[key] = widget
        self._stack.addWidget(widget)

    def navigate_to(self, key: str, *, record_history: bool = True) -> None:
        if key not in self._page_widgets:
            return
        if record_history:
            if self._history_idx < 0 or self._history[self._history_idx] != key:
                self._history = self._history[: self._history_idx + 1]
                self._history.append(key)
                self._history_idx = len(self._history) - 1

        self._stack.setCurrentWidget(self._page_widgets[key])
        self._crumb_lbl.setText(_PAGE_TITLES.get(key, key.title()))

        if key == "folders":
            self.folders_view.refresh_lists()
        elif key == "find":
            self.find_view.set_mode("all", trigger_search=bool(self.find_view._search_input.text().strip()))
        elif key == "docs":
            self.find_view.set_layout_mode("list")
            self.find_view.set_mode("documents", trigger_search=bool(self.find_view._search_input.text().strip()))
            self.find_view.focus_input()
        elif key == "images":
            self.find_view.set_layout_mode("grid")
            self.find_view.set_mode("images", trigger_search=bool(self.find_view._search_input.text().strip()))
            self.find_view.focus_input()

        for nav_key, (btn, icon_kind) in self._nav_buttons.items():
            is_active = nav_key == key
            btn.setProperty("active", is_active)
            btn.setIcon(
                make_glyph_icon(
                    icon_kind,
                    color=COLOR_ACCENT if is_active else COLOR_TEXT_SECONDARY,
                    size=16,
                )
            )
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self._btn_back.setEnabled(self._history_idx > 0)
        self._btn_fwd.setEnabled(self._history_idx < len(self._history) - 1)

    def go_back(self) -> None:
        if self._history_idx > 0:
            self._history_idx -= 1
            self.navigate_to(self._history[self._history_idx], record_history=False)

    def go_forward(self) -> None:
        if self._history_idx < len(self._history) - 1:
            self._history_idx += 1
            self.navigate_to(self._history[self._history_idx], record_history=False)

    def _focus_search(self) -> None:
        self._top_search.setFocus()
        self._top_search.selectAll()

    def _on_top_search_enter(self) -> None:
        self._on_search_requested(self._top_search.text())

    def _on_find_query_submitted(self, query: str) -> None:
        q = query.strip()
        if q:
            self.home_view.record_search(q)
            self._top_search.setText(q)

    def _on_search_requested(self, query: str) -> None:
        q = query.strip()
        if q:
            self.home_view.record_search(q)
            self._top_search.setText(q)
        self.navigate_to("find")
        if q:
            self.find_view.set_query_and_search(q, mode="all")
        else:
            self.find_view.focus_input()

    def _on_folders_dropped_on_home(self, folders: list[str]) -> None:
        if not folders:
            return
        box = QMessageBox(self)
        box.setWindowTitle("Add Folder to SmartVault")
        folder_preview = folders[0] if len(folders) == 1 else f"{len(folders)} folders"
        box.setText(f"Where would you like to index {folder_preview}?")
        box.setInformativeText(
            "Photos and Documents & OCR are kept in separate libraries so search results never mix."
        )
        btn_photos = box.addButton("Visual Photo Search", QMessageBox.ButtonRole.AcceptRole)
        btn_docs = box.addButton("Documents & OCR", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()

        clicked = box.clickedButton()
        if clicked is btn_photos:
            self.navigate_to("folders")
            self.folders_view.enqueue_folders(folders, "photos")
        elif clicked is btn_docs:
            self.navigate_to("folders")
            self.folders_view.enqueue_folders(folders, "docs")

    def _set_status(self, state: str, label: str) -> None:
        self._status_pill.setText(label)
        self._status_pill.setProperty("state", state)
        self._status_pill.style().unpolish(self._status_pill)
        self._status_pill.style().polish(self._status_pill)

    def set_engine_ready(self, ready: bool) -> None:
        self._engine_ready = ready
        self._status_pill.setToolTip("")
        if ready:
            self._set_status("ready", "Ready")
        else:
            self._set_status("loading", "Warming up...")

    def set_engine_error(self, message: str) -> None:
        """Surface startup or background engine failures honestly in red instead of faking Ready."""
        self._engine_ready = False
        self._set_status("error", "Error")
        self._status_pill.setToolTip(message)
        self.folders_view.show_error(message)

    def _on_busy_changed(self, busy: bool, label: str) -> None:
        if busy:
            self._set_status("busy", label)
        else:
            self.set_engine_ready(self._engine_ready)

    def refresh_counts(self) -> None:
        photos = self.container.pipeline.get_status().total_indexed_files
        docs = self.container.doc_pipeline.get_status().total_docs
        self._meter_counts.setText(f"{photos} photos • {docs} docs")

    def closeEvent(self, event) -> None:
        self.find_view.shutdown()
        super().closeEvent(event)
