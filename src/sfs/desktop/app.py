"""Standalone PySide6 SmartVault Desktop Window entry point."""

from __future__ import annotations

from pathlib import Path
import signal
import sys
import threading

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.main_window import SmartVaultWindow
from sfs.desktop.workers import IdleModelManager


def run_smartvault_window(data_dir: Path | None = None) -> int:
    """Launch the standalone resizable SmartVault PySide6 Desktop Window."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("SmartVault")
    app.setQuitOnLastWindowClosed(True)

    settings = Settings(data_dir=data_dir) if data_dir else Settings()
    container = SfsContainer(settings=settings)
    idle_mgr = IdleModelManager(container, idle_seconds=600.0)

    container.pipeline.start_worker()
    container.monitor.start()

    class _StartupBridge(QObject):
        ready = Signal()
        reconciled = Signal()

    bridge = _StartupBridge()
    window = SmartVaultWindow(container, idle_mgr)
    bridge.ready.connect(lambda: (window.set_engine_ready(True), window.refresh_counts()))
    bridge.reconciled.connect(lambda: (window.refresh_counts(), window.folders_view.refresh_lists()))

    def _startup_bg() -> None:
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
        bridge.ready.emit()

        try:
            container.reconciler.reconcile_all_roots()
            container.doc_pipeline.reconcile_all_roots()
        except Exception:
            pass
        bridge.reconciled.emit()

    threading.Thread(target=_startup_bg, name="sfs-window-startup", daemon=True).start()

    # 10-minute idle RAM auto-unload check
    idle_timer = QTimer()
    idle_timer.setInterval(60_000)
    idle_timer.timeout.connect(idle_mgr.check_and_unload)
    idle_timer.start()

    # Allow clean Ctrl+C exit when launched from terminal
    sig_timer = QTimer()
    sig_timer.setInterval(250)
    sig_timer.timeout.connect(lambda: None)
    sig_timer.start()
    signal.signal(signal.SIGINT, lambda *_: app.quit())

    window.show()
    try:
        return app.exec()
    finally:
        sig_timer.stop()
        idle_timer.stop()
        container.close()
