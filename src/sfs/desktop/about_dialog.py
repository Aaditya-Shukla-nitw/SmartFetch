"""About & Diagnostics dialog: version, install channel, logs folder, and update check."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sfs.__version__ import APP_DESCRIPTION, APP_NAME, GITHUB_REPO, __version__
from sfs.desktop.platform_win import is_packaged_msix
from sfs.desktop.updater import UpdateInfo, check_for_update

logger = logging.getLogger(__name__)


class _UpdateCheckBridge(QObject):
    finished = Signal(object, str)  # (UpdateInfo | None, error_message)


class AboutDialog(QDialog):
    """Lightweight dialog showing app version, privacy summary, logs folder, and update check."""

    def __init__(self, data_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._data_dir = data_dir
        self._update_info: UpdateInfo | None = None
        self._bridge = _UpdateCheckBridge(self)
        self._bridge.finished.connect(self._on_update_result)

        self.setWindowTitle(f"About {APP_NAME}")
        self.setMinimumWidth(420)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(10)

        title = QLabel(f"{APP_NAME}  v{__version__}")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        desc = QLabel(APP_DESCRIPTION)
        desc.setWordWrap(True)
        desc.setObjectName("MutedText")
        layout.addWidget(desc)

        channel = "Microsoft Store (automatic updates)" if is_packaged_msix() else "Direct Windows Install"
        info_lbl = QLabel(
            f"<b>Install channel:</b> {channel}<br>"
            f"<b>Privacy:</b> 100% local indexing & search — your files never leave this PC.<br>"
            f"<b>Data folder:</b> {self._data_dir}"
        )
        info_lbl.setWordWrap(True)
        layout.addWidget(info_lbl)

        self._update_status = QLabel("")
        self._update_status.setWordWrap(True)
        self._update_status.setObjectName("MutedText")
        self._update_status.hide()
        layout.addWidget(self._update_status)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self._logs_btn = QPushButton("Open Logs Folder")
        self._logs_btn.clicked.connect(self._open_logs_folder)
        btn_row.addWidget(self._logs_btn)

        self._check_btn = QPushButton("Check for Updates")
        self._check_btn.clicked.connect(self._start_update_check)
        if is_packaged_msix():
            self._check_btn.setEnabled(False)
            self._check_btn.setToolTip("Microsoft Store updates this app automatically.")
        btn_row.addWidget(self._check_btn)

        btn_row.addStretch(1)

        close_btn = QPushButton("Close")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)

        layout.addSpacing(6)
        layout.addLayout(btn_row)

    def _open_logs_folder(self) -> None:
        log_dir = self._data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_dir)))

    def _start_update_check(self) -> None:
        if self._update_info is not None:
            QDesktopServices.openUrl(QUrl(self._update_info.download_url))
            return

        if not GITHUB_REPO.strip():
            self._update_status.setText(
                "Update channel is not configured yet. Set GITHUB_REPO in src/sfs/__version__.py when ready to publish."
            )
            self._update_status.show()
            return

        self._check_btn.setEnabled(False)
        self._update_status.setText("Checking for updates...")
        self._update_status.show()

        def _worker() -> None:
            try:
                info = check_for_update()
                self._bridge.finished.emit(info, "")
            except Exception as exc:
                logger.exception("Manual update check failed")
                self._bridge.finished.emit(None, str(exc))

        threading.Thread(target=_worker, name="sfs-update-check", daemon=True).start()

    def _on_update_result(self, info: object, error: str) -> None:
        self._check_btn.setEnabled(True)
        if error:
            self._update_status.setText(f"Could not check for updates: {error}")
            self._update_status.show()
            return
        if isinstance(info, UpdateInfo):
            self._update_info = info
            self._update_status.setText(f"Update available: v{info.version}. Click below to download.")
            self._check_btn.setText(f"Download v{info.version}")
            self._update_status.show()
        else:
            self._update_status.setText(f"You are up to date (v{__version__}).")
            self._update_status.show()
