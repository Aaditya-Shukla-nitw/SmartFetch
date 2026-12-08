"""Frozen Windows GUI entry point for SmartVault (PyInstaller / MSIX)."""

from __future__ import annotations

import os
import sys

# Ensure Hugging Face hub never uses XET or prints symlink warnings before imports
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def main() -> int:
    from sfs.desktop.app import run_smartvault_window

    return run_smartvault_window()


if __name__ == "__main__":
    sys.exit(main())
