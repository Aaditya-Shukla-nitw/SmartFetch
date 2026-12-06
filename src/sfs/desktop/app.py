"""Standalone PySide6 SmartVault Desktop Window entry point."""

from __future__ import annotations

from pathlib import Path
import os
import signal
import sys
import threading

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import QApplication

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.main_window import SmartVaultWindow
from sfs.desktop.workers import IdleModelManager


def install_sigint_quit(
    app: QApplication,
    window: SmartVaultWindow,
    *,
    interval_ms: int = 100,
    on_quit=None,
) -> tuple[QTimer, dict[str, bool], object]:
    """Wire SIGINT so Ctrl+C in a Windows terminal closes the window and quits Qt on the main thread."""
    interrupted = {"flag": False}

    def _handle_sigint(_signum, _frame) -> None:
        interrupted["flag"] = True

    signal.signal(signal.SIGINT, _handle_sigint)

    def _poll_sigint() -> None:
        if interrupted["flag"]:
            timer.stop()
            window.close()
            if callable(on_quit):
                on_quit()
            else:
                app.quit()

    timer = QTimer()
    timer.setInterval(interval_ms)
    timer.timeout.connect(_poll_sigint)
    timer.start()
    return timer, interrupted, _handle_sigint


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
        from concurrent.futures import ThreadPoolExecutor

        def _warm_vision() -> None:
            preload_fn = getattr(container.vision_embedder, "preload_search_model", None)
            if callable(preload_fn):
                try:
                    preload_fn()
                except Exception:
                    pass

        def _warm_doc() -> None:
            ensure_doc_fn = getattr(container.text_embedder, "_ensure_loaded", None)
            if callable(ensure_doc_fn):
                try:
                    ensure_doc_fn()
                except Exception:
                    pass

        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="sfs-warmup") as pool:
            f1 = pool.submit(_warm_vision)
            f2 = pool.submit(_warm_doc)
            f1.result()
            f2.result()
        bridge.ready.emit()

        def _rec_photos() -> None:
            try:
                container.reconciler.reconcile_all_roots()
            except Exception:
                pass

        def _rec_docs() -> None:
            try:
                container.doc_pipeline.reconcile_all_roots()
            except Exception:
                pass

        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="sfs-startup-rec") as pool:
            r1 = pool.submit(_rec_photos)
            r2 = pool.submit(_rec_docs)
            r1.result()
            r2.result()
        bridge.reconciled.emit()

    threading.Thread(target=_startup_bg, name="sfs-window-startup", daemon=True).start()

    # 10-minute idle RAM auto-unload check
    idle_timer = QTimer()
    idle_timer.setInterval(60_000)
    idle_timer.timeout.connect(idle_mgr.check_and_unload)
    idle_timer.start()

    # Allow clean, immediate Ctrl+C exit when launched from Windows terminal
    sig_timer, interrupted, _sig_handler = install_sigint_quit(app, window, interval_ms=100)

    window.show()
    try:
        code = app.exec()
    finally:
        sig_timer.stop()
        idle_timer.stop()
        QThreadPool.globalInstance().clear()
        try:
            container.close()
        except Exception:
            pass

    if interrupted["flag"] or QThreadPool.globalInstance().activeThreadCount() > 0:
        # Exit immediately even if a background C++ ONNX/PDF call is still mid-batch
        os._exit(0 if interrupted["flag"] else code)
    return code
