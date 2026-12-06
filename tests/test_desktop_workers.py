"""Tests for native PySide6 desktop workers: side-by-side search, strict mode tabs, idle RAM unload, previews."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.workers import (
    IdleModelManager,
    render_image_preview_png,
    render_pdf_page_png,
    run_desktop_search,
)
from tests.conftest import CountingVisionEmbedder
from tests.test_docs_ocr import MockTextEmbedder


def test_desktop_search_side_by_side_and_strict_mode_tabs(
    tmp_path: Path, sample_images_dir: dict[str, Path]
) -> None:
    vision = CountingVisionEmbedder()
    text = MockTextEmbedder()
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    container = SfsContainer(settings=settings, vision_embedder=vision, text_embedder=text)

    try:
        # Index 3 visual photos
        container.pipeline.index_directory(sample_images_dir["root"])

        # Index 2 documents (1 text + 1 docx)
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()
        (docs_dir / "electricity_bill.txt").write_text(
            "Monthly electricity utility invoice INV-88412\n", encoding="utf-8"
        )
        container.doc_pipeline.index_directory(docs_dir)

        # 1. Default "all" mode returns BOTH docs and images separately (for side-by-side display)
        both = run_desktop_search(container, "electricity suit", mode="all", seq_id=1)
        assert len(both.doc_results) >= 1
        assert len(both.image_results) >= 1
        assert both.seq_id == 1

        # 2. Strict "documents" tab returns ONLY documents (zero images)
        only_docs = run_desktop_search(container, "electricity", mode="documents", seq_id=2)
        assert len(only_docs.doc_results) >= 1
        assert only_docs.image_results == []

        # 3. Strict "images" tab returns ONLY visual images (zero documents)
        only_imgs = run_desktop_search(container, "a guy in a suit", mode="images", seq_id=3)
        assert only_imgs.doc_results == []
        assert len(only_imgs.image_results) >= 1
        assert only_imgs.image_results[0].filename == "DSC_002.png"

        # 4. Strict "pdf" filter returns empty when only .txt is indexed
        only_pdf = run_desktop_search(container, "electricity", mode="pdf", seq_id=4)
        assert only_pdf.doc_results == []
        assert only_pdf.image_results == []
    finally:
        container.close()


def test_idle_model_manager_unloads_after_timeout(tmp_path: Path) -> None:
    vision = CountingVisionEmbedder()
    text = MockTextEmbedder()
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    container = SfsContainer(settings=settings, vision_embedder=vision, text_embedder=text)

    try:
        mgr = IdleModelManager(container, idle_seconds=600.0)
        t0 = mgr._last_activity

        # Before 10 minutes: stays warm
        assert mgr.check_and_unload(now=t0 + 300.0) is False
        assert vision.unload_calls == 0 and text.unload_calls == 0

        # After 10 minutes: unloads both models once
        assert mgr.check_and_unload(now=t0 + 601.0) is True
        assert vision.unload_calls == 1 and text.unload_calls == 1

        # Calling again while still idle does not redundantly unload
        assert mgr.check_and_unload(now=t0 + 900.0) is False
        assert vision.unload_calls == 1
    finally:
        container.close()


def test_preview_renderers_and_pyside6_imports(tmp_path: Path) -> None:
    # Verify PySide6 desktop modules import cleanly
    import sfs.desktop.folders_dialog  # noqa: F401
    import sfs.desktop.launcher  # noqa: F401
    import sfs.desktop.preview_popup  # noqa: F401
    import sfs.desktop.tray  # noqa: F401
    import sfs.desktop.win_glass  # noqa: F401

    img = Image.new("RGB", (400, 200), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), "TEST PDF", fill=(0, 0, 0))

    png_path = tmp_path / "pic.png"
    pdf_path = tmp_path / "doc.pdf"
    img.save(png_path, "PNG")
    img.save(pdf_path, "PDF")

    assert render_image_preview_png(png_path).startswith(b"\x89PNG")
    assert render_pdf_page_png(pdf_path, page_num=1).startswith(b"\x89PNG")


def test_persistent_search_thread_handles_multiple_consecutive_searches(
    tmp_path: Path, sample_images_dir: dict[str, Path]
) -> None:
    """Verify the persistent SearchThread works reliably across 5 consecutive searches."""
    import time
    from PySide6.QtCore import QCoreApplication
    from sfs.desktop.workers import make_qt_search_thread

    app = QCoreApplication.instance() or QCoreApplication([])
    vision = CountingVisionEmbedder()
    text = MockTextEmbedder()
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    container = SfsContainer(settings=settings, vision_embedder=vision, text_embedder=text)

    try:
        container.pipeline.index_directory(sample_images_dir["root"])
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()
        (docs_dir / "bill.txt").write_text("Electricity invoice INV-12345\n", encoding="utf-8")
        container.doc_pipeline.index_directory(docs_dir)

        received = []
        thread = make_qt_search_thread(container)
        thread.finished_search.connect(lambda b: received.append(b))
        thread.start()

        try:
            queries = [
                ("electricity", "all"),
                ("suit", "images"),
                ("INV-12345", "documents"),
                ("sunset", "images"),
                ("bill", "all"),
            ]
            for seq, (q, mode) in enumerate(queries, start=1):
                before = len(received)
                thread.submit(q, mode, seq, 5)
                deadline = time.monotonic() + 3.0
                while len(received) == before and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.01)
                assert len(received) == before + 1, f"Search #{seq} ({q!r}) did not emit!"
                assert received[-1].seq_id == seq
        finally:
            thread.stop()
    finally:
        container.close()
