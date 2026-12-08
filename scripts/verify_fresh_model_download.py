"""Local pre-release smoke test: wipe cached AI models, simulate console=False (None stdio),
download both real ONNX models from Hugging Face, and verify photo + document indexing & search.

Run before pushing a release:
    .\\.venv\\Scripts\\python.exe scripts\\verify_fresh_model_download.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.core.types import SearchQuery
from sfs.platform.hf_env import ensure_windowed_stdio_and_hf_env


def main() -> int:
    real_stdout = sys.stdout
    real_stderr = sys.stderr

    def _log(msg: str) -> None:
        real_stdout.write(msg + "\n")
        real_stdout.flush()

    tmp_root = Path(tempfile.mkdtemp(prefix="sfs_fresh_models_"))
    models_dir = tmp_root / "models"
    data_dir = tmp_root / "data"
    sample_dir = tmp_root / "samples"

    try:
        # 1. Start with a completely empty models directory (delete if anything existed)
        if models_dir.exists():
            shutil.rmtree(models_dir)
        sample_dir.mkdir(parents=True, exist_ok=True)

        # Create a real document and a real photo
        (sample_dir / "smart_fetch_notes.txt").write_text(
            "Smart Fetch finds local documents and photos at the speed of thought.\n",
            encoding="utf-8",
        )
        img = Image.new("RGB", (320, 320), color=(240, 120, 40))
        ImageDraw.Draw(img).ellipse((40, 40, 280, 280), fill=(255, 220, 90))
        img.save(sample_dir / "orange_sun.png", "PNG")

        # 2. Simulate PyInstaller windowed app (console=False -> stdout & stderr are None)
        sys.stdout = None  # type: ignore[assignment]
        sys.stderr = None  # type: ignore[assignment]
        ensure_windowed_stdio_and_hf_env()

        settings = Settings(data_dir=data_dir, models_dir=models_dir)
        container = SfsContainer(settings=settings)
        try:
            _log("1/4 Downloading BGE-small text model from scratch & indexing document...")
            doc_summary = container.doc_pipeline.index_directory(sample_dir)
            assert doc_summary["indexed"] >= 1, f"Doc indexing failed: {doc_summary}"
            assert container.doc_repo.count_chunks() >= 1, "No document chunks stored"

            _log("2/4 Searching indexed document with fresh BGE-small model...")
            doc_hits = container.doc_search_engine.search("speed of thought local documents")
            assert any(h.filename == "smart_fetch_notes.txt" for h in doc_hits), (
                f"Expected smart_fetch_notes.txt in {doc_hits}"
            )

            _log("3/4 Downloading MobileCLIP-S0 vision model from scratch & indexing photo...")
            photo_summary = container.pipeline.index_directory(sample_dir)
            assert photo_summary["indexed"] == 1, f"Photo indexing failed: {photo_summary}"

            _log("4/4 Searching indexed photo with fresh MobileCLIP-S0 model...")
            photo_hits = container.search_engine.search(SearchQuery(query="orange sun circle"))
            assert any(h.filename == "orange_sun.png" for h in photo_hits), (
                f"Expected orange_sun.png in {photo_hits}"
            )
            _log("PASS: Fresh model download (console=False), indexing, and search all succeeded!")
        finally:
            container.close()
    finally:
        sys.stdout = real_stdout
        sys.stderr = real_stderr
        shutil.rmtree(tmp_root, ignore_errors=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
