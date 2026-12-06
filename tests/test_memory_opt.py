"""Regression tests for Memory Optimization Phase 1 (lazy startup, idle unload, Windows working-set trim)."""

from __future__ import annotations

from pathlib import Path
import sys

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.desktop.workers import IdleModelManager
from sfs.docs.embedder import OnnxBgeTextEmbedder
from sfs.models.vision_clip import MobileClipVisionEmbedder
from sfs.platform.memory import get_process_rss_mb, release_unused_memory
from tests.conftest import CountingVisionEmbedder
from tests.test_docs_ocr import MockTextEmbedder


def test_release_unused_memory_and_rss_reporting() -> None:
    rss = get_process_rss_mb()
    trimmed = release_unused_memory()
    if sys.platform == "win32":
        assert rss > 0.0
        assert trimmed is True
    else:
        assert rss >= 0.0
        assert trimmed is False


def test_default_settings_use_lazy_startup_and_two_minute_idle_unload(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    assert settings.preload_models_on_startup is False
    assert settings.idle_unload_seconds == 120.0
    assert settings.onnx_enable_cpu_mem_arena is False


def test_idle_model_manager_skips_unload_while_indexing_is_active(
    tmp_path: Path, monkeypatch
) -> None:
    vision = CountingVisionEmbedder()
    text = MockTextEmbedder()
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    container = SfsContainer(settings=settings, vision_embedder=vision, text_embedder=text)

    trim_calls = {"count": 0}

    def _fake_release() -> bool:
        trim_calls["count"] += 1
        return True

    monkeypatch.setattr("sfs.desktop.workers.release_unused_memory", _fake_release)

    try:
        mgr = IdleModelManager(container, idle_seconds=120.0)
        t0 = mgr._last_activity

        # Simulate active document indexing: must NOT unload even past 120s
        container.doc_pipeline._indexing = True
        assert mgr.check_and_unload(now=t0 + 200.0) is False
        assert vision.unload_calls == 0
        assert text.unload_calls == 0
        assert trim_calls["count"] == 0

        # Indexing finishes; 60s later still warm because activity was refreshed
        container.doc_pipeline._indexing = False
        assert mgr.check_and_unload(now=t0 + 260.0) is False
        assert vision.unload_calls == 0

        # 121s after indexing finished: unloads both models and trims working set
        assert mgr.check_and_unload(now=t0 + 321.0) is True
        assert vision.unload_calls == 1
        assert text.unload_calls == 1
        assert trim_calls["count"] == 1
    finally:
        container.close()


def test_onnx_embedders_unload_triggers_memory_release(monkeypatch) -> None:
    vis_trims = {"count": 0}
    doc_trims = {"count": 0}

    monkeypatch.setattr(
        "sfs.models.vision_clip.release_unused_memory",
        lambda: vis_trims.__setitem__("count", vis_trims["count"] + 1) or True,
    )
    monkeypatch.setattr(
        "sfs.docs.embedder.release_unused_memory",
        lambda: doc_trims.__setitem__("count", doc_trims["count"] + 1) or True,
    )

    vis = MobileClipVisionEmbedder()
    vis._vis_session = object()
    vis._txt_session = object()
    vis.unload_image_encoder()
    assert vis._vis_session is None
    assert vis._txt_session is not None
    assert vis_trims["count"] == 1

    vis.unload_all()
    assert vis._txt_session is None
    assert vis_trims["count"] == 2

    doc = OnnxBgeTextEmbedder()
    doc._session = object()
    doc._tokenizer = object()
    doc.unload()
    assert doc._session is None
    assert doc._tokenizer is None
    assert doc_trims["count"] == 1
