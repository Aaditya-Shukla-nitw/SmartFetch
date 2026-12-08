"""Safe stdio & Hugging Face Hub environment guards for windowed (console=False) builds."""

from __future__ import annotations

import os
import sys


def ensure_windowed_stdio_and_hf_env() -> None:
    """Ensure sys.stdout/stderr are writable and HF progress bars are disabled.

    In PyInstaller windowed builds (console=False), sys.stdout and sys.stderr are None.
    Without this guard, tqdm inside huggingface_hub.hf_hub_download() crashes with:
        AttributeError: 'NoneType' object has no attribute 'write'
    """
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    try:
        from huggingface_hub.utils import disable_progress_bars

        disable_progress_bars()
    except ImportError:
        pass
