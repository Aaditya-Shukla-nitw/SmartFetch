"""Windows System Tray host, global Ctrl+Shift+F hotkey, and 10-minute idle RAM unload."""

from __future__ import annotations

from pathlib import Path
import signal
import sys
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.folders_dialog import FoldersDialog
from sfs.desktop.launcher import QuickLauncherWindow
from sfs.desktop.win_glass import create_global_hotkey_filter
from sfs.desktop.workers import IdleModelManager


def _create_tray_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor("#6E5FF0"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 16, 16)
    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(14, 24, 36, 24, 5, 5)
    p.drawRoundedRect(14, 18, 16, 9, 4, 4)
    p.end()
    return QIcon(pix)


def run_desktop_app(data_dir: Path | None = None) -> int:
    """Launch the native Windows PySide6 Quick Launcher & System Tray app."""
    app = QApplication(sys.argv)
    app.setApplicationName("NextGenFS")
    app.setQuitOnLastWindowClosed(False)

    settings = Settings(data_dir=data_dir) if data_dir else Settings()
    container = SfsContainer(settings=settings)
    idle_mgr = IdleModelManager(container, idle_seconds=600.0)

    # Start background file watcher + offline reconciliation + warm up search text model
    container.pipeline.start_worker()
    container.monitor.start()

    from PySide6.QtCore import QObject, Signal

    class _StartupBridge(QObject):
        ready = Signal()

    startup_bridge = _StartupBridge()

    launcher = QuickLauncherWindow(container, idle_mgr)
    startup_bridge.ready.connect(lambda: (launcher.set_engine_ready(True), launcher.refresh_counts_meta()))

    def _startup_bg() -> None:
        # 1. Load BOTH lightweight search models FIRST (offline-first, < 1s) so search is ready immediately!
        preload_fn = getattr(container.vision_embedder, "preload_search_model", None)
        if callable(preload_fn):
            try:
                preload_fn()
            except Exception:
                pass
        ensure_doc_fn = getattr(container.text_embedder, "_ensure_loaded", None)
        if callable(ensure_doc_fn):
            try:
                ensure_doc_fn()
            except Exception:
                pass
        startup_bridge.ready.emit()

        # 2. Only AFTER search is ready, reconcile folders quietly in the background
        try:
            container.reconciler.reconcile_all_roots()
            container.doc_pipeline.reconcile_all_roots()
        except Exception:
            pass

    threading.Thread(target=_startup_bg, name="sfs-desktop-startup", daemon=True).start()
    folders_dialog = FoldersDialog(container)
    folders_dialog.counts_changed.connect(launcher.refresh_counts_meta)
    launcher.open_folders_requested.connect(lambda: (folders_dialog.refresh_lists(), folders_dialog.show(), folders_dialog.raise_()))

    # Global Hotkey: Ctrl + Shift + F
    hotkey_filter = create_global_hotkey_filter(launcher.toggle_launcher)
    app.installNativeEventFilter(hotkey_filter)

    # 10-minute idle RAM auto-unload check (runs once per minute)
    idle_timer = QTimer()
    idle_timer.setInterval(60_000)
    idle_timer.timeout.connect(idle_mgr.check_and_unload)
    idle_timer.start()

    # Windows System Tray Icon
    tray_icon = _create_tray_icon()
    app.setWindowIcon(tray_icon)
    tray = QSystemTrayIcon(tray_icon, app)
    tray.setToolTip("NextGenFS — Press Ctrl + Shift + F to search")

    menu = QMenu()
    act_search = QAction("Quick Search  (Ctrl + Shift + F)", menu)
    act_search.triggered.connect(launcher.show_launcher)
    act_folders = QAction("Manage Folders...", menu)
    act_folders.triggered.connect(lambda: (folders_dialog.refresh_lists(), folders_dialog.show(), folders_dialog.raise_()))
    act_quit = QAction("Quit NextGenFS", menu)

    def _quit_cleanly() -> None:
        sig_timer.stop()
        idle_timer.stop()
        hotkey_filter.unregister()
        tray.hide()
        launcher.hide_launcher()
        launcher.shutdown()
        container.close()
        app.quit()

    # Let Python process Ctrl+C (SIGINT) cleanly while Qt's C++ event loop is running
    signal.signal(signal.SIGINT, lambda *_: _quit_cleanly())
    sig_timer = QTimer()
    sig_timer.setInterval(250)
    sig_timer.timeout.connect(lambda: None)
    sig_timer.start()

    act_quit.triggered.connect(_quit_cleanly)
    menu.addAction(act_search)
    menu.addAction(act_folders)
    menu.addSeparator()
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: launcher.toggle_launcher()
        if reason == QSystemTrayIcon.ActivationReason.Trigger
        else None
    )
    tray.show()

    # Pop open immediately on launch so user sees the frosted-glass launcher right away
    launcher.show_launcher()

    try:
        return app.exec()
    finally:
        hotkey_filter.unregister()
        container.close()
