"""Main resizable SmartVault Desktop Window (shared application shell built on the design system)."""

from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sfs.__version__ import APP_NAME, __version__
from sfs.container import SfsContainer
from sfs.desktop.about_dialog import AboutDialog
from sfs.desktop.design import (
    COLORS,
    SPACE,
    EmptyState,
    FeedbackBanner,
    IconButton,
    NavItemButton,
    StatusBadge,
    build_stylesheet,
    fluent_pixmap,
    make_app_icon,
)
from sfs.desktop.views.find_view import FindView
from sfs.desktop.views.folders_view import FoldersView
from sfs.desktop.views.home_view import HomeView
from sfs.desktop.workers import IdleModelManager

logger = logging.getLogger(__name__)

_PAGE_TITLES: dict[str, str] = {
    "home": "Home",
    "find": "Find",
    "docs": "Documents",
    "images": "Images",
    "collections": "Collections",
    "folders": "Folder Watch",
    "organize": "Organize",
}

# (key, label, fluent icon) grouped into navigation sections; a str entry starts a new labelled group
_NAV_LAYOUT: list[tuple[str, str, str] | str] = [
    ("home", "Home", "home"),
    ("find", "Find", "search"),
    "Library",
    ("docs", "Documents", "document"),
    ("images", "Images", "image"),
    ("collections", "Collections", "collections"),
    "Manage",
    ("folders", "Folder Watch", "folder_watch"),
    ("organize", "Organize", "organize"),
]

SIDEBAR_WIDTH = 224
SIDEBAR_COMPACT_WIDTH = 64
COMPACT_BREAKPOINT = 1000
FEEDBACK_TIMEOUT_MS = 5000


class _PhasePlaceholderView(QWidget):
    """Honest placeholder for views that are not yet available, using the shared EmptyState."""

    def __init__(
        self,
        icon_name: str,
        title: str,
        description: str,
        on_open_folders,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE.xxxl, SPACE.xxxl, SPACE.xxxl, SPACE.xxxl)
        lay.addStretch(1)

        self.empty_state = EmptyState(
            icon_name,
            title,
            description,
            action_text="Open Folder Watch",
        )
        self.empty_state.setMaximumWidth(520)
        self.empty_state.action_clicked.connect(on_open_folders)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.empty_state)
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
        self._engine_error: str | None = None
        self._busy_label: str | None = None
        self._history: list[str] = []
        self._history_idx: int = -1
        self._nav_buttons: dict[str, tuple[NavItemButton, str]] = {}
        self._nav_group_labels: list[QLabel] = []
        self._page_widgets: dict[str, QWidget] = {}
        self._current_key: str = ""
        self._sidebar_compact = False
        self._photo_count = 0
        self._doc_count = 0

        self.setWindowTitle("SmartVault")
        self.setWindowIcon(make_app_icon())
        self.setMinimumSize(880, 560)
        self._apply_initial_geometry()
        self.setStyleSheet(build_stylesheet())

        central = QWidget()
        central.setObjectName("MainCentral")
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # The sidebar stays fixed while the right-hand area swaps between pages.
        root_layout.addWidget(self._build_sidebar())

        # --- Right column: top bar, feedback host, stacked pages ---
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)
        right_col.addWidget(self._build_top_bar())

        feedback_host = QFrame()
        feedback_host.setObjectName("FeedbackHost")
        fh_lay = QVBoxLayout(feedback_host)
        fh_lay.setContentsMargins(SPACE.xxl, SPACE.md, SPACE.xxl, 0)
        fh_lay.setSpacing(0)
        self.feedback_banner = FeedbackBanner(dismissible=True)
        fh_lay.addWidget(self.feedback_banner)
        self._feedback_host = feedback_host
        feedback_host.setVisible(False)
        self.feedback_banner.dismissed.connect(lambda: self._feedback_host.setVisible(False))
        right_col.addWidget(feedback_host)

        self._feedback_timer = QTimer(self)
        self._feedback_timer.setSingleShot(True)
        self._feedback_timer.timeout.connect(self.clear_feedback)

        self._stack = QStackedWidget()
        right_col.addWidget(self._stack, 1)
        root_layout.addLayout(right_col, 1)

        # --- Pages ---
        self.home_view = HomeView()
        # Pages emit user intent; this shell decides how navigation and cross-page actions work.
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
        # Documents and Images share FindView configured to their strict isolated mode
        self._page_widgets["docs"] = self.find_view
        self._page_widgets["images"] = self.find_view
        self._register_page(
            "collections",
            _PhasePlaceholderView(
                "collections",
                "Collections — Coming Soon",
                "Smart visual photo collections are coming soon.",
                lambda: self.navigate_to("folders"),
            ),
        )
        self._register_page(
            "organize",
            _PhasePlaceholderView(
                "organize",
                "Smart Sort (Organize) — Coming Soon",
                "Privacy-first natural-language folder organization is coming soon.",
                lambda: self.navigate_to("folders"),
            ),
        )

        self._install_shortcuts()
        self.navigate_to("home")
        self.refresh_counts()
        self._apply_responsive_layout(self.width())

    # ------------------------------------------------------------------
    # Shell construction
    # ------------------------------------------------------------------

    def _apply_initial_geometry(self) -> None:
        """Open at a comfortable size that never exceeds the available screen area."""
        width, height = 1180, 760
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            if avail.width() > 0 and avail.height() > 0:
                width = max(self.minimumWidth(), min(width, int(avail.width() * 0.92)))
                height = max(self.minimumHeight(), min(height, int(avail.height() * 0.92)))
        self.resize(width, height)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setAccessibleName("Main navigation")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        self._sidebar = sidebar

        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(SPACE.md, SPACE.lg, SPACE.md, SPACE.lg)
        sb_lay.setSpacing(SPACE.xs)
        self._sidebar_layout = sb_lay

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(SPACE.sm, 0, SPACE.sm, SPACE.md)
        brand_row.setSpacing(SPACE.sm + 2)
        brand_icon = QLabel()
        brand_icon.setPixmap(make_app_icon().pixmap(24, 24))
        brand_icon.setAccessibleName(f"{APP_NAME} logo")
        self._brand_title = QLabel(APP_NAME)
        self._brand_title.setObjectName("BrandTitle")
        brand_row.addWidget(brand_icon)
        brand_row.addWidget(self._brand_title)
        brand_row.addStretch(1)
        sb_lay.addLayout(brand_row)

        for entry in _NAV_LAYOUT:
            if isinstance(entry, str):
                sb_lay.addSpacing(SPACE.md)
                group_lbl = QLabel(entry.upper())
                group_lbl.setObjectName("NavGroupLabel")
                sb_lay.addWidget(group_lbl)
                sb_lay.addSpacing(SPACE.xs)
                self._nav_group_labels.append(group_lbl)
                continue
            key, label, icon_name = entry
            btn = NavItemButton(label, icon_name, accessible_name=f"{label} page")
            btn.clicked.connect(lambda _checked=False, k=key: self.navigate_to(k))
            sb_lay.addWidget(btn)
            self._nav_buttons[key] = (btn, icon_name)

        sb_lay.addStretch(1)

        # Indexed library meter at the bottom of the sidebar
        meter = QFrame()
        meter.setObjectName("SidebarMeter")
        m_lay = QVBoxLayout(meter)
        m_lay.setContentsMargins(SPACE.md, SPACE.sm + 2, SPACE.md, SPACE.sm + 2)
        m_lay.setSpacing(2)
        m_title = QLabel("Indexed library")
        m_title.setObjectName("MeterTitle")
        self._meter_counts = QLabel("0 photos • 0 docs")
        self._meter_counts.setObjectName("MeterCounts")
        self._meter_counts.setWordWrap(True)
        m_lay.addWidget(m_title)
        m_lay.addWidget(self._meter_counts)
        self._meter = meter
        sb_lay.addWidget(meter)
        return sidebar

    def _build_top_bar(self) -> QFrame:
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(56)
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(SPACE.lg, SPACE.sm + 2, SPACE.lg, SPACE.sm + 2)
        tb_lay.setSpacing(SPACE.xs)

        self._btn_back = IconButton("arrow_left", "Back (Alt+Left)", size=36)
        self._btn_back.setAccessibleName("Back")
        self._btn_back.clicked.connect(self.go_back)
        self._btn_fwd = IconButton("arrow_right", "Forward (Alt+Right)", size=36)
        self._btn_fwd.setAccessibleName("Forward")
        self._btn_fwd.clicked.connect(self.go_forward)

        crumb_box = QFrame()
        crumb_box.setObjectName("BreadcrumbBox")
        crumb_box.setMinimumHeight(36)
        c_lay = QHBoxLayout(crumb_box)
        c_lay.setContentsMargins(SPACE.md, SPACE.xs, SPACE.md, SPACE.xs)
        c_lay.setSpacing(SPACE.sm)
        root_lbl = QLabel(APP_NAME)
        root_lbl.setObjectName("BreadcrumbRoot")
        chevron = QLabel()
        chevron.setPixmap(fluent_pixmap("arrow_right", color=COLORS.text_secondary, size=12))
        self._crumb_lbl = QLabel("Home")
        self._crumb_lbl.setObjectName("BreadcrumbText")
        self._crumb_lbl.setAccessibleName("Current page")
        c_lay.addWidget(root_lbl)
        c_lay.addWidget(chevron)
        c_lay.addWidget(self._crumb_lbl)
        c_lay.addStretch(1)

        self._status_pill = StatusBadge("Warming up...", state="loading")
        self._about_btn = QPushButton(f"v{__version__}")
        self._about_btn.setObjectName("AboutVersionButton")
        self._about_btn.setFixedHeight(32)
        self._about_btn.setStyleSheet(
            f"QPushButton#AboutVersionButton {{"
            f" background: {COLORS.surface}; color: {COLORS.text_secondary};"
            f" border: 1px solid {COLORS.border}; border-radius: 8px;"
            f" padding: 0 10px; font-weight: 600; font-size: 12px; }}"
            f"QPushButton#AboutVersionButton:hover {{"
            f" background: {COLORS.bg}; color: {COLORS.text_primary}; }}"
        )
        self._about_btn.setToolTip(f"About {APP_NAME}, Logs & Updates")
        self._about_btn.setAccessibleName(f"About {APP_NAME}")
        self._about_btn.clicked.connect(self.show_about_dialog)

        tb_lay.addWidget(self._btn_back)
        tb_lay.addWidget(self._btn_fwd)
        tb_lay.addSpacing(SPACE.sm)
        tb_lay.addWidget(crumb_box, 1)
        tb_lay.addSpacing(SPACE.sm)
        tb_lay.addWidget(self._status_pill)
        tb_lay.addWidget(self._about_btn)
        return top_bar

    def show_about_dialog(self) -> None:
        dlg = AboutDialog(self.container.settings.data_dir, self)
        dlg.exec()

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._focus_search)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._focus_search)
        QShortcut(QKeySequence("Alt+Left"), self, activated=self.go_back)
        QShortcut(QKeySequence("Alt+Right"), self, activated=self.go_forward)
        # Ctrl+1..7 jump straight to each sidebar page
        for idx, key in enumerate(self._nav_buttons.keys(), start=1):
            QShortcut(
                QKeySequence(f"Ctrl+{idx}"),
                self,
                activated=lambda k=key: self.navigate_to(k),
            )

    # ------------------------------------------------------------------
    # Responsive layout
    # ------------------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_responsive_layout(event.size().width())

    def _apply_responsive_layout(self, width: int) -> None:
        compact = width < COMPACT_BREAKPOINT
        if compact == self._sidebar_compact and self._sidebar.width() in (
            SIDEBAR_WIDTH,
            SIDEBAR_COMPACT_WIDTH,
        ):
            return
        self._sidebar_compact = compact
        self._sidebar.setFixedWidth(SIDEBAR_COMPACT_WIDTH if compact else SIDEBAR_WIDTH)
        margin = SPACE.sm if compact else SPACE.md
        self._sidebar_layout.setContentsMargins(margin, SPACE.lg, margin, SPACE.lg)
        self._brand_title.setVisible(not compact)
        self._meter.setVisible(not compact)
        for lbl in self._nav_group_labels:
            lbl.setVisible(not compact)
        for btn, _icon in self._nav_buttons.values():
            btn.set_compact(compact)

    def is_sidebar_compact(self) -> bool:
        return self._sidebar_compact

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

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

        self._current_key = key
        self._stack.setCurrentWidget(self._page_widgets[key])
        title = _PAGE_TITLES.get(key, key.title())
        self._crumb_lbl.setText(title)
        self.setWindowTitle(f"{title} — SmartVault")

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

        for nav_key, (btn, _icon) in self._nav_buttons.items():
            btn.set_active(nav_key == key)

        self._btn_back.setEnabled(self._history_idx > 0)
        self._btn_fwd.setEnabled(self._history_idx < len(self._history) - 1)

    def current_page(self) -> str:
        return self._current_key

    def go_back(self) -> None:
        if self._history_idx > 0:
            self._history_idx -= 1
            self.navigate_to(self._history[self._history_idx], record_history=False)

    def go_forward(self) -> None:
        if self._history_idx < len(self._history) - 1:
            self._history_idx += 1
            self.navigate_to(self._history[self._history_idx], record_history=False)

    def _focus_search(self) -> None:
        if self._current_key not in ("find", "docs", "images"):
            self.navigate_to("find")
        self.find_view.focus_input()

    def _on_find_query_submitted(self, query: str) -> None:
        q = query.strip()
        if q:
            self.home_view.record_search(q)

    def _on_search_requested(self, query: str) -> None:
        q = query.strip()
        if q:
            self.home_view.record_search(q)
        self.navigate_to("find")
        if q:
            self.find_view.set_query_and_search(q, mode="all")
        else:
            self.find_view.focus_input()

    def _on_folders_dropped_on_home(self, folders: list[str]) -> None:
        if not folders:
            return
        self.raise_()
        self.activateWindow()
        self.navigate_to("folders")
        self.folders_view.enqueue_folders(folders, "both")
        n = len(folders)
        self.notify(
            f"Added {n} folder{'s' if n != 1 else ''} to Folder Watch. Indexing has started in the background.",
            tone="success",
        )

    # ------------------------------------------------------------------
    # Application-wide feedback
    # ------------------------------------------------------------------

    def notify(self, message: str, *, tone: str = "info", timeout_ms: int | None = None) -> None:
        """Show consistent app-wide feedback. Errors stay until dismissed; others auto-hide."""
        self.feedback_banner.show_message(message, tone=tone)
        self._feedback_host.setVisible(True)
        self._feedback_timer.stop()
        if tone != "error":
            self._feedback_timer.start(FEEDBACK_TIMEOUT_MS if timeout_ms is None else timeout_ms)

    def clear_feedback(self) -> None:
        self._feedback_timer.stop()
        self.feedback_banner.clear()
        self._feedback_host.setVisible(False)

    def _status_tooltip(self) -> str:
        library = f"{self._photo_count} photos and {self._doc_count} documents indexed."
        if self._engine_error:
            return self._engine_error
        if self._busy_label:
            return f"{self._busy_label} {library}"
        if self._engine_ready:
            return f"Search is ready. {library}"
        return f"Loading search engines... {library}"

    def _set_status(self, state: str, label: str) -> None:
        self._status_pill.set_status(state, label)
        self._status_pill.setToolTip(self._status_tooltip())

    def set_engine_ready(self, ready: bool) -> None:
        self._engine_ready = ready
        self._engine_error = None
        if ready:
            self._set_status("ready", "Ready")
        else:
            self._set_status("loading", "Warming up...")

    def set_engine_error(self, message: str) -> None:
        """Surface startup or background engine failures honestly instead of faking Ready."""
        logger.error("SmartVault engine error: %s", message)
        self._engine_ready = False
        self._engine_error = message
        self._set_status("error", "Error")
        self.folders_view.show_error(message)
        self.notify(message, tone="error")

    def _on_busy_changed(self, busy: bool, label: str) -> None:
        if busy:
            self._busy_label = label
            self._set_status("busy", label)
        else:
            self._busy_label = None
            if self._engine_error:
                self._set_status("error", "Error")
            else:
                self.set_engine_ready(self._engine_ready)

    def refresh_counts(self) -> None:
        self._photo_count = self.container.pipeline.get_status().total_indexed_files
        self._doc_count = self.container.doc_pipeline.get_status().total_docs
        self._meter_counts.setText(f"{self._photo_count} photos • {self._doc_count} docs")
        self._meter.setToolTip(
            f"{self._photo_count} photos in Visual Photo Search, {self._doc_count} documents in Documents."
        )
        self._status_pill.setToolTip(self._status_tooltip())

    def closeEvent(self, event) -> None:
        self._feedback_timer.stop()
        self.find_view.shutdown()
        self.folders_view.shutdown()
        super().closeEvent(event)
