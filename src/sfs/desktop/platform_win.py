"""Windows desktop integration: AppUserModelID, MSIX detection, icon, logging, single-instance."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from sfs.__version__ import APP_SLUG, APP_USER_MODEL_ID

logger = logging.getLogger(__name__)


def set_windows_app_id(app_id: str = APP_USER_MODEL_ID) -> bool:
    """Set Windows taskbar AppUserModelID so the app groups under its own icon."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        fn = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        fn.argtypes = [wintypes.LPCWSTR]
        fn.restype = ctypes.c_long  # HRESULT
        hr = fn(app_id)
        return hr == 0
    except (AttributeError, OSError, TypeError):
        logger.exception("Failed to set Windows AppUserModelID")
        return False


def is_packaged_msix() -> bool:
    """Return True if running inside an MSIX / Microsoft Store package."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        fn = ctypes.windll.kernel32.GetCurrentPackageFullName
        fn.argtypes = [ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR]
        fn.restype = wintypes.LONG
        length = wintypes.UINT(0)
        rc = fn(ctypes.byref(length), None)
        # 122 = ERROR_INSUFFICIENT_BUFFER (meaning we ARE in a package); 15700 = APPMODEL_ERROR_NO_PACKAGE
        return rc == 122 and length.value > 0
    except (AttributeError, OSError, TypeError):
        return False


def resolve_app_icon_path() -> Path | None:
    """Locate the app .ico in both frozen PyInstaller bundles and source checkouts."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "app_icon.ico")
    # Source checkout: src/sfs/desktop/platform_win.py -> repo root -> packaging/assets/app_icon.ico
    repo_root = Path(__file__).resolve().parents[3]
    candidates.append(repo_root / "packaging" / "assets" / "app_icon.ico")
    for path in candidates:
        if path.exists():
            return path
    return None


def load_app_icon() -> QIcon:
    """Load the application QIcon, returning an empty QIcon if missing."""
    path = resolve_app_icon_path()
    return QIcon(str(path)) if path else QIcon()


def configure_file_logging(data_dir: Path) -> Path:
    """Attach a rotating file handler under <data_dir>/logs/app.log."""
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{APP_SLUG}.log"

    root_logger = logging.getLogger()
    # Avoid duplicating handlers if called more than once
    for h in root_logger.handlers:
        if isinstance(h, RotatingFileHandler) and Path(getattr(h, "baseFilename", "")) == log_file:
            return log_file

    handler = RotatingFileHandler(
        log_file,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    root_logger.addHandler(handler)
    if root_logger.level == logging.NOTSET or root_logger.level > logging.INFO:
        root_logger.setLevel(logging.INFO)
    return log_file


class SingleInstanceGuard(QObject):
    """Ensure only one desktop window runs per user/data-dir; focus existing on second launch."""

    activate_requested = Signal()

    def __init__(self, server_name: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._server_name = server_name
        self._server: QLocalServer | None = None

    def try_acquire(self) -> bool:
        """Return True if this process owns the lock; False if another instance was notified."""
        probe = QLocalSocket(self)
        probe.connectToServer(self._server_name)
        if probe.waitForConnected(250):
            probe.write(b"ACTIVATE")
            probe.flush()
            probe.waitForBytesWritten(250)
            probe.disconnectFromServer()
            return False

        # Clean up stale socket from a previous crashed process
        QLocalServer.removeServer(self._server_name)
        server = QLocalServer(self)
        if not server.listen(self._server_name):
            logger.warning("SingleInstanceGuard could not listen on %s: %s", self._server_name, server.errorString())
            return True  # Do not block launch if IPC is unavailable
        server.newConnection.connect(self._on_new_connection)
        self._server = server
        return True

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if sock is not None:
                sock.waitForReadyRead(100)
                sock.readAll()
                sock.disconnectFromServer()
                sock.deleteLater()
        self.activate_requested.emit()

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server.deleteLater()
            self._server = None
