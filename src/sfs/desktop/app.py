"""Standalone PySide6 SmartVault Desktop Window entry point."""

from __future__ import annotations

from pathlib import Path
import logging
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

logger = logging.getLogger(__name__)


def _install_win32_ctrl_c_handler(on_ctrl_c) -> object | None:
    """Register a native Windows SetConsoleCtrlHandler so Ctrl+C fires even inside Qt's Win32 loop."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)

        @handler_type
        def _ctrl_handler(ctrl_type: int) -> bool:
            # 0 = CTRL_C_EVENT, 1 = CTRL_BREAK_EVENT, 2 = CTRL_CLOSE_EVENT
            if ctrl_type in (0, 1, 2):
                on_ctrl_c()
                return True
            return False

        ctypes.windll.kernel32.SetConsoleCtrlHandler(_ctrl_handler, True)
        return _ctrl_handler  # Caller MUST keep reference alive so GC doesn't collect callback
    except Exception:
        return None


def install_sigint_quit(
    app: QApplication,
    window: SmartVaultWindow,
    *,
    interval_ms: int = 100,
    on_quit=None,
    enable_win32_console_handler: bool = True,
    force_exit_delay_s: float = 0.6,
) -> tuple[QTimer, dict[str, bool], object]:
    """Wire SIGINT + Win32 Console Ctrl+C so terminal Ctrl+C always closes Qt and exits promptly."""
    interrupted = {"flag": False}

    def _trigger_interrupt() -> None:
        if interrupted["flag"]:
            return
        interrupted["flag"] = True
        if on_quit is None and force_exit_delay_s > 0:
            # Guarantee terminal exits even if Qt main thread or C++ ONNX is blocked
            def _force_exit() -> None:
                threading.Event().wait(force_exit_delay_s)
                os._exit(130)

            threading.Thread(target=_force_exit, name="sfs-ctrlc-watchdog", daemon=True).start()

    def _handle_sigint(_signum, _frame) -> None:
        _trigger_interrupt()

    signal.signal(signal.SIGINT, _handle_sigint)
    win32_ref = _install_win32_ctrl_c_handler(_trigger_interrupt) if enable_win32_console_handler else None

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
    # Keep win32_ref attached to timer so ctypes callback stays alive for the lifetime of the app
    timer._win32_ctrl_handler = win32_ref  # type: ignore[attr-defined]
    return timer, interrupted, _handle_sigint


def run_smartvault_window(data_dir: Path | None = None) -> int:
    """Launch the standalone resizable SmartVault PySide6 Desktop Window."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("SmartVault")
    app.setQuitOnLastWindowClosed(True)

    settings = Settings(data_dir=data_dir) if data_dir else Settings()
    container = SfsContainer(settings=settings)
    idle_mgr = IdleModelManager(container, idle_seconds=settings.idle_unload_seconds)

    container.pipeline.start_worker()
    container.monitor.start()

    class _StartupBridge(QObject):
        ready = Signal()
        warmup_failed = Signal(str)
        reconciled = Signal()
        reconcile_failed = Signal(str)

    bridge = _StartupBridge()
    window = SmartVaultWindow(container, idle_mgr)
    bridge.ready.connect(lambda: (window.set_engine_ready(True), window.refresh_counts()))
    bridge.warmup_failed.connect(window.set_engine_error)
    bridge.reconciled.connect(lambda: (window.refresh_counts(), window.folders_view.refresh_lists()))
    bridge.reconcile_failed.connect(window.folders_view.show_error)

    def _startup_bg() -> None:
        from concurrent.futures import ThreadPoolExecutor

        if settings.preload_models_on_startup:
            warmup_errors: list[str] = []

            def _warm_vision() -> None:
                preload_fn = getattr(container.vision_embedder, "preload_search_model", None)
                if callable(preload_fn):
                    try:
                        preload_fn()
                    except Exception as exc:
                        logger.exception("Vision model preload failed")
                        warmup_errors.append(f"Vision model: {exc}")

            def _warm_doc() -> None:
                ensure_doc_fn = getattr(container.text_embedder, "_ensure_loaded", None)
                if callable(ensure_doc_fn):
                    try:
                        ensure_doc_fn()
                    except Exception as exc:
                        logger.exception("Document text model preload failed")
                        warmup_errors.append(f"Document model: {exc}")

            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="sfs-warmup") as pool:
                f1 = pool.submit(_warm_vision)
                f2 = pool.submit(_warm_doc)
                f1.result()
                f2.result()

            if warmup_errors:
                bridge.warmup_failed.emit("Model startup error — " + "; ".join(warmup_errors))
            else:
                bridge.ready.emit()
        else:
            # Lazy on-demand loading: stay Ready immediately with minimal baseline RAM;
            # each AI model loads only when the user actually runs a Photo or Document search.
            bridge.ready.emit()

        rec_errors: list[str] = []

        def _rec_photos() -> None:
            try:
                container.reconciler.reconcile_all_roots()
            except Exception as exc:
                logger.exception("Startup photo reconciliation failed")
                rec_errors.append(f"Photos sync: {exc}")

        def _rec_docs() -> None:
            try:
                container.doc_pipeline.reconcile_all_roots()
            except Exception as exc:
                logger.exception("Startup document reconciliation failed")
                rec_errors.append(f"Documents sync: {exc}")

        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="sfs-startup-rec") as pool:
            r1 = pool.submit(_rec_photos)
            r2 = pool.submit(_rec_docs)
            r1.result()
            r2.result()

        if rec_errors:
            bridge.reconcile_failed.emit("Startup sync error — " + "; ".join(rec_errors))
        bridge.reconciled.emit()

    threading.Thread(target=_startup_bg, name="sfs-window-startup", daemon=True).start()

    # Idle RAM auto-unload check (defaults to 2 minutes, checked every 30s)
    idle_timer = QTimer()
    idle_timer.setInterval(30_000)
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
            logger.exception("Error while closing SfsContainer on exit")

    if interrupted["flag"] or QThreadPool.globalInstance().activeThreadCount() > 0:
        # Exit immediately even if a background C++ ONNX/PDF call is still mid-batch
        os._exit(0 if interrupted["flag"] else code)
    return code
