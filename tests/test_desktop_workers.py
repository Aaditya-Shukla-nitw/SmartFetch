"""Tests for native PySide6 desktop workers: side-by-side search, strict mode tabs, idle RAM unload, previews."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop import workers
from sfs.desktop.preview_popup import PreviewPopup
from sfs.desktop.tray import _warm_search_models
from sfs.desktop.workers import (
    IdleModelManager,
    render_image_preview_png,
    render_pdf_page_png,
    run_desktop_search,
)
from tests.conftest import CountingVisionEmbedder
from tests.test_docs_ocr import MockTextEmbedder


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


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
    import sfs.desktop.folders_dialog
    import sfs.desktop.launcher
    import sfs.desktop.preview_popup
    import sfs.desktop.tray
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


def test_quick_launcher_preview_renders_without_blocking_ui(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    main_thread_id = threading.get_ident()
    render_started = threading.Event()
    release_render = threading.Event()
    worker_thread_ids: list[int] = []
    image_path = tmp_path / "preview.png"
    Image.new("RGB", (32, 24), color=(30, 80, 120)).save(image_path)
    original_render = workers.render_image_preview_png

    def _slow_render(path, *, max_size=(900, 900)):
        worker_thread_ids.append(threading.get_ident())
        render_started.set()
        if not release_render.wait(3.0):
            raise TimeoutError("Test did not release preview rendering.")
        return original_render(path, max_size=max_size)

    monkeypatch.setattr(workers, "render_image_preview_png", _slow_render)
    popup = PreviewPopup()
    try:
        popup.show_image(str(image_path), image_path.name)
        assert render_started.wait(2.0)

        ui_timer_fired = threading.Event()
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, ui_timer_fired.set)
        qapp.processEvents()

        assert ui_timer_fired.is_set()
        assert worker_thread_ids[0] != main_thread_id

        release_render.set()
        deadline = time.monotonic() + 2.0
        while popup._canvas.pixmap().isNull() and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert not popup._canvas.pixmap().isNull()
    finally:
        release_render.set()
        popup.shutdown()
        popup.close()


def test_tray_startup_surfaces_model_warmup_failures() -> None:
    class _Vision:
        def preload_search_model(self) -> None:
            raise OSError("local vision model is unavailable")

    class _Text:
        loaded = False

        def _ensure_loaded(self) -> None:
            self.loaded = True

    class _Container:
        vision_embedder = _Vision()
        text_embedder = _Text()

    container = _Container()
    errors = _warm_search_models(container, enabled=True)

    assert errors == ["Vision model: local vision model is unavailable"]
    assert container.text_embedder.loaded
    assert _warm_search_models(container, enabled=False) == []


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
