"""Frozen Windows GUI entry point for SmartVault (PyInstaller / MSIX).

Supports `--self-test` for automated post-build verification inside the real
frozen executable (exercises ONNX Runtime SessionOptions, Hugging Face + httpx,
SQLite + sqlite_vec + schema.sql, pypdfium2, docx, pptx, WinRT OCR, and
SmartVaultWindow creation from an isolated temp directory).
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

# Ensure Hugging Face hub never uses XET or prints symlink warnings before imports
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def _write_crash_log(exc_text: str) -> Path | None:
    try:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "NextGenFileSystem" / "logs"
        base.mkdir(parents=True, exist_ok=True)
        crash_file = base / "startup-error.log"
        crash_file.write_text(exc_text, encoding="utf-8")
        return crash_file
    except Exception:
        return None


def main() -> int:
    if "--self-test" in sys.argv:
        try:
            from sfs.runtime_check import run_runtime_self_test

            run_runtime_self_test(check_window=True)
            return 0
        except Exception:
            tb = traceback.format_exc()
            _write_crash_log(tb)
            print(tb, file=sys.stderr)
            return 1

    try:
        from sfs.desktop.app import run_smartvault_window

        return run_smartvault_window()
    except SystemExit:
        raise
    except Exception:
        tb = traceback.format_exc()
        _write_crash_log(tb)
        raise


if __name__ == "__main__":
    sys.exit(main())
