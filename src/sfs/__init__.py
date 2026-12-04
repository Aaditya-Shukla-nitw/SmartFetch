"""NextGenFileSystem (SFS) — Privacy-first local Semantic File System."""

import os

# Disable flaky Xet CAS middleware and Windows non-admin symlink warnings before huggingface_hub loads
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

__version__ = "0.1.0"
