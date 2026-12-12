"""Capture deterministic SmartVault desktop UI screenshots across key screens and window sizes."""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

SIZES: tuple[tuple[int, int], ...] = ((880, 560), (1180, 760))
SCREENS: tuple[str, ...] = ("home", "folders", "find", "docs", "images", "preview")


class _SnapshotVisionEmbedder:
    dim = 16
    model_id = "snapshot-vision-16d"
    is_ready = True

    def embed_images(self, images: Sequence[Image.Image]) -> np.ndarray:
        rows = []
        for img in images:
            arr = np.asarray(img.convert("RGB").resize((16, 16)), dtype=np.float32)
            v = np.zeros(self.dim, dtype=np.float32)
            v[0] = float(arr[:, :, 0].mean()) / 255.0
            v[1] = float(arr[:, :, 1].mean()) / 255.0
            v[2] = float(arr[:, :, 2].mean()) / 255.0
            v[3] = 1.0
            norm = float(np.linalg.norm(v)) or 1.0
            rows.append(v / norm)
        return np.vstack(rows).astype(np.float32)

    def embed_query_text(self, query: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        v[0], v[1], v[2], v[3] = 0.6, 0.5, 0.4, 1.0
        return (v / float(np.linalg.norm(v))).astype(np.float32)

    def unload(self) -> None:
        return None


class _SnapshotTextEmbedder:
    dim = 32
    model_id = "snapshot-text-32d"
    is_ready = True

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        v[0] = 3.0
        for token in text.lower().split():
            h = int(hashlib.md5(token.encode("utf-8")).hexdigest()[:8], 16)
            v[1 + (h % (self.dim - 1))] += 0.4
        norm = float(np.linalg.norm(v)) or 1.0
        return (v / norm).astype(np.float32)

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        return np.vstack([self._vec(t) for t in texts]).astype(np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        return self._vec(query)

    def unload(self) -> None:
        return None


class _SnapshotOcrBackend:
    is_available = True

    def ocr_image(self, image: Image.Image) -> str:
        return (
            "Quarterly Architecture Compliance Review 2026\n"
            "Summary: All local storage and offline search checks passed.\n"
            "Department: Platform Engineering — Document Reference ARCH-2026-Q4."
        )


def _make_photo(path: Path, bg: tuple[int, int, int], accent: tuple[int, int, int], label: str) -> None:
    img = Image.new("RGB", (480, 320), color=bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([28, 28, 452, 292], outline=accent, width=6)
    draw.ellipse([160, 70, 320, 230], fill=accent)
    draw.text((48, 250), label, fill=(255, 255, 255))
    img.save(path, "PNG")


def _make_pdf(path: Path) -> None:
    pages = []
    for page_idx in (1, 2):
        page = Image.new("RGB", (600, 780), color=(252, 253, 255))
        draw = ImageDraw.Draw(page)
        draw.rectangle([36, 36, 564, 744], outline=(203, 213, 225), width=2)
        draw.text((64, 68), f"Enterprise Architecture Compliance Review — Page {page_idx}", fill=(17, 24, 39))
        for line_i in range(12):
            y = 130 + line_i * 42
            draw.rectangle([64, y, 520 - (line_i % 3) * 60, y + 14], fill=(226, 232, 240))
        pages.append(page)
    pages[0].save(path, "PDF", save_all=True, append_images=pages[1:])


def seed_stress_workspace(base_dir: Path, *, use_real: bool = False, seed: int | None = None):
    """Create a temporary SfsContainer populated with synthetic or sampled real files."""
    import shutil

    from sfs.config import Settings
    from sfs.container import SfsContainer

    settings = Settings(
        data_dir=base_dir / "data",
        models_dir=base_dir / "models",
        excluded_dir_names=set(),
    )
    container = SfsContainer(
        settings=settings,
        vision_embedder=_SnapshotVisionEmbedder(),
        text_embedder=_SnapshotTextEmbedder(),
        ocr_backend=_SnapshotOcrBackend(),
    )

    # Keep generated paths short enough for Windows' legacy file APIs when pytest
    # supplies a deeply nested sandbox temp directory.
    docs_dir = base_dir / "Docs"
    photos_dir = base_dir / "Photos"
    empty_dir = base_dir / "Empty"
    for d in (docs_dir, photos_dir, empty_dir):
        d.mkdir(parents=True, exist_ok=True)

    pdf_path: Path | None = None
    try:
        if use_real:
            try:
                from scripts.real_library_smoke import sample_real_files
            except ModuleNotFoundError:
                from real_library_smoke import sample_real_files

            sample = sample_real_files(n_images=3, n_docs=2, seed=seed)
            for src in sample.images:
                shutil.copy2(src, photos_dir / src.name)
            for src in sample.docs:
                dst = docs_dir / src.name
                shutil.copy2(src, dst)
                if pdf_path is None:
                    pdf_path = dst
    except Exception:
        container.close()
        raise

    if not use_real or pdf_path is None:
        pdf_path = docs_dir / "Architecture_Review.pdf"
        _make_pdf(pdf_path)
        (docs_dir / "Budget_Notes.txt").write_text(
            "Quarterly Architecture Compliance Review 2026 budget reconciliation notes and local audit checklist.",
            encoding="utf-8",
        )
        _make_photo(
            photos_dir / "IMG_20260718_Sunset.png",
            (234, 120, 56),
            (37, 99, 235),
            "Sunset Panorama",
        )
        _make_photo(
            photos_dir / "IMG_20260719_Mountain.png",
            (34, 139, 92),
            (245, 158, 11),
            "Mountain Trail",
        )
        _make_photo(
            photos_dir / "IMG_20260720_City_Skyline_Blue_Hour_Architecture.png",
            (30, 58, 138),
            (96, 165, 250),
            "City Skyline",
        )
        _make_photo(
            photos_dir / "IMG_20260721_Conference_Whiteboard_Architecture_Diagram.png",
            (71, 85, 105),
            (22, 163, 74),
            "Architecture Diagram",
        )

    container.root_repo.add_root(str(photos_dir))
    container.root_repo.add_root(str(empty_dir))
    container.doc_root_repo.add_root(str(docs_dir))
    container.doc_root_repo.add_root(str(empty_dir))

    container.pipeline.index_directory(photos_dir, recursive=True)
    container.doc_pipeline.index_directory(docs_dir, recursive=True)
    return container, pdf_path


def _pump(app, duration: float = 0.08) -> None:
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


def _wait_until(app, predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.015)


def capture_snapshots(
    out_dir: Path, *, native: bool = False, use_real: bool = False, seed: int | None = None
) -> list[Path]:
    """Launch SmartVaultWindow, populate stress states, and grab PNG snapshots."""
    if not native:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QSize
    from PySide6.QtGui import QFont, QFontDatabase, QResizeEvent
    from PySide6.QtWidgets import QApplication

    from sfs.desktop.main_window import SmartVaultWindow

    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    if not native and os.name == "nt":
        fonts_dir = Path(r"C:\Windows\Fonts")
        for fname in ("SegUIVar.ttf", "segoeui.ttf", "seguisb.ttf", "segoeuib.ttf"):
            fpath = fonts_dir / fname
            if fpath.is_file():
                QFontDatabase.addApplicationFont(str(fpath))
        app.setFont(QFont("Segoe UI", 10))
    saved: list[Path] = []

    with tempfile.TemporaryDirectory(prefix="smartvault_snap_") as tmp:
        container, _pdf_path = seed_stress_workspace(Path(tmp), use_real=use_real, seed=seed)
        win = None
        try:
            win = SmartVaultWindow(container)
            win.set_engine_ready(True)
            win.refresh_counts()
            win.show()
            _pump(app, 0.1)

            doc_hits = container.doc_search_engine.search("architecture", limit=5)
            first_doc_hit = doc_hits[0] if doc_hits else None

            for width, height in SIZES:
                old_size = win.size()
                win.resize(width, height)
                win.resizeEvent(QResizeEvent(QSize(width, height), old_size))
                _pump(app, 0.08)

                for screen in SCREENS:
                    win.clear_feedback()
                    if screen == "home":
                        win.find_view.preview_pane.hide()
                        win.navigate_to("home")
                        win.home_view._search_input.setText("architecture compliance 2026")
                        win._on_search_requested("architecture compliance 2026", "content")
                        _wait_until(
                            app,
                            lambda: win.find_view._search_state == "results",
                            timeout=8.0,
                        )
                    elif screen == "folders":
                        win.navigate_to("folders")
                        win.notify(
                            "Index synchronization failed: could not access Z:\\OfflineDrive.",
                            tone="error",
                        )
                    elif screen == "find":
                        win.find_view.preview_pane.hide()
                        win.navigate_to("find")
                        win.find_view.set_query_and_search("architecture", mode="all")
                        _wait_until(
                            app,
                            lambda: (
                                win.find_view._last_bundle is not None
                                and len(win.find_view._last_bundle.doc_results) > 0
                                and len(win.find_view._last_bundle.image_results) > 0
                            ),
                        )
                    elif screen == "docs":
                        win.find_view.preview_pane.hide()
                        win.navigate_to("docs")
                        win.find_view.set_query_and_search("architecture", mode="documents")
                        _wait_until(
                            app,
                            lambda: (
                                win.find_view._last_bundle is not None
                                and win.find_view._last_bundle.mode == "documents"
                                and len(win.find_view._last_bundle.doc_results) > 0
                            ),
                        )
                    elif screen == "images":
                        win.find_view.preview_pane.hide()
                        win.navigate_to("images")
                        win.find_view.set_query_and_search("architecture", mode="images")
                        _wait_until(
                            app,
                            lambda: (
                                win.find_view._last_bundle is not None
                                and win.find_view._last_bundle.mode == "images"
                                and len(win.find_view._last_bundle.image_results) > 0
                            ),
                        )
                    elif screen == "preview":
                        win.navigate_to("find")
                        win.find_view.set_query_and_search("architecture", mode="all")
                        _wait_until(
                            app,
                            lambda: (
                                win.find_view._last_bundle is not None
                                and len(win.find_view._last_bundle.doc_results) > 0
                            ),
                        )
                        if first_doc_hit is not None:
                            pane = win.find_view.preview_pane
                            pane.load_item(first_doc_hit.path, first_doc_hit)
                            _wait_until(app, lambda: len(pane._page_pixmaps) >= 1)
                            win.find_view._sync_results_orientation()

                    _pump(app, 0.1)
                    dest = out_dir / f"{screen}_{width}x{height}.png"
                    pix = win.grab()
                    pix.save(str(dest), "PNG")
                    saved.append(dest)
        finally:
            if win is not None:
                win.close()
                _pump(app, 0.05)
            container.close()

    return saved


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture SmartVault desktop UI snapshots.")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / ".tmp_snapshots", help="Output folder for PNGs")
    parser.add_argument(
        "--native",
        action="store_true",
        help="Render with the native Windows platform plugin (real fonts & DPI) instead of offscreen",
    )
    parser.add_argument(
        "--real",
        action="store_true",
        help="Sample 3 random real indexed images + 2 random real indexed docs into an isolated temp workspace",
    )
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed for --real sampling")
    args = parser.parse_args(argv)
    files = capture_snapshots(args.out, native=args.native, use_real=args.real, seed=args.seed)
    mode = "native" if args.native else "offscreen"
    src_label = "real-sample" if args.real else "synthetic"
    print(f"Captured {len(files)} UI snapshots ({mode}, {src_label}) -> {args.out}")
    for f in files:
        print(f"  {f.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
