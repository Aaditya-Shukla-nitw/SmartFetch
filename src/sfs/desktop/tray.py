"""Windows System Tray host, global Ctrl+Shift+F hotkey, and 10-minute idle RAM unload."""

from __future__ import annotations

import logging
import signal
import sys
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.folders_dialog import FoldersDialog
from sfs.desktop.launcher import QuickLauncherWindow
from sfs.desktop.win_glass import create_global_hotkey_filter
from sfs.desktop.workers import IdleModelManager, shutdown_indexing_workers

logger = logging.getLogger(__name__)


def _warm_search_models(container: SfsContainer, enabled: bool) -> list[str]:
    if not enabled:
        return []

    errors: list[str] = []
    warmers = (
        ("Vision model", getattr(container.vision_embedder, "preload_search_model", None)),
        ("Document model", getattr(container.text_embedder, "_ensure_loaded", None)),
    )
    for label, warm in warmers:
        if not callable(warm):
            continue
        try:
            warm()
        except Exception as exc:
            logger.exception("%s startup warm-up failed", label)
            errors.append(f"{label}: {exc}")
    return errors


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
        warmup_failed = Signal(str)
        reconcile_failed = Signal(str)

    startup_bridge = _StartupBridge()

    launcher = QuickLauncherWindow(container, idle_mgr)
    startup_bridge.ready.connect(lambda: (launcher.set_engine_ready(True), launcher.refresh_counts_meta()))
    startup_bridge.warmup_failed.connect(launcher.set_engine_error)
    startup_bridge.reconcile_failed.connect(launcher.show_background_error)

    def _startup_bg() -> None:
        warmup_errors = _warm_search_models(container, settings.preload_models_on_startup)
        if warmup_errors:
            startup_bridge.warmup_failed.emit("Search engine startup failed — " + "; ".join(warmup_errors))
        else:
            startup_bridge.ready.emit()

        reconciliation_errors: list[str] = []

        def _reconcile(label: str, operation) -> None:
            try:
                operation()
            except Exception as exc:
                logger.exception("%s startup reconciliation failed", label)
                reconciliation_errors.append(f"{label}: {exc}")

        photo_thread = threading.Thread(
            target=_reconcile,
            args=("Photo", container.reconciler.reconcile_all_roots),
            name="sfs-tray-photo-reconcile",
        )
        doc_thread = threading.Thread(
            target=_reconcile,
            args=("Document", container.doc_pipeline.reconcile_all_roots),
            name="sfs-tray-doc-reconcile",
        )
        photo_thread.start()
        doc_thread.start()
        photo_thread.join()
        doc_thread.join()
        if reconciliation_errors:
            startup_bridge.reconcile_failed.emit(
                "Startup folder sync failed — " + "; ".join(reconciliation_errors)
            )

    startup_thread = threading.Thread(
        target=_startup_bg,
        name="sfs-desktop-startup",
        daemon=True,
    )
    startup_thread.start()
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

    shutdown_started = False
    container_closed = False

    def _quit_cleanly() -> None:
        nonlocal shutdown_started, container_closed
        if shutdown_started:
            return
        shutdown_started = True
        sig_timer.stop()
        idle_timer.stop()
        hotkey_filter.unregister()
        tray.hide()
        launcher.hide_launcher()
        launcher.shutdown()
        shutdown_indexing_workers(container)
        startup_thread.join()
        container.close()
        container_closed = True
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
        if not container_closed:
            launcher.shutdown()
            shutdown_indexing_workers(container)
            startup_thread.join()
            container.close()
