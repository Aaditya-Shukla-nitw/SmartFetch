"""Tests for fast JPEG extraction, tiny-icon filtering, batching, deduplication, and single unload."""

from __future__ import annotations

import shutil
from pathlib import Path
from PIL import Image

from sfs.container import SfsContainer
from sfs.core.types import SearchQuery
from tests.conftest import _solid_band_image


def test_tiny_icon_filtered_out(test_container: SfsContainer, tmp_path: Path) -> None:
    tiny = tmp_path / "favicon_32.png"
    Image.new("RGB", (32, 32), color=(120, 40, 40)).save(tiny)
    assert test_container.pipeline.index_file(tiny) == "skipped"
    assert test_container.file_repo.get_by_path(str(tiny)) is None


def test_high_res_jpeg_preserves_dimensions(test_container: SfsContainer, tmp_path: Path) -> None:
    jpg = tmp_path / "photo_12mp.jpg"
    Image.new("RGB", (3000, 2000), color=(30, 30, 35)).save(jpg, format="JPEG", quality=90)
    assert test_container.pipeline.index_file(jpg) == "indexed"
    rec = test_container.file_repo.get_by_path(test_container.platform.normalize_path(jpg))
    assert rec is not None and rec.width == 3000 and rec.height == 2000


def test_batching_dedup_and_single_unload(
    test_container: SfsContainer, sample_images_dir: dict[str, Path], tmp_path: Path
) -> None:
    folder = tmp_path / "mixed"
    folder.mkdir()

    # 8 distinct images + 2 duplicate copies of suit image = 10 files, 8 unique contents
    for i in range(7):
        im = _solid_band_image((240, 130, 50), (20, 90, 195))
        im.putpixel((i, i), (i * 25 % 255, 10, 20))
        im.save(folder / f"sunset_{i}.png")
    shutil.copy2(sample_images_dir["suit"], folder / "suit_1.png")
    shutil.copy2(sample_images_dir["suit"], folder / "suit_2.png")
    shutil.copy2(sample_images_dir["suit"], folder / "suit_3.png")

    summary = test_container.pipeline.index_directory(folder, batch_size=5)
    assert summary["indexed"] == 10
    assert summary["deduplicated"] == 2
    assert test_container.file_repo.get_counts() == {"files": 10, "contents": 8}
    assert test_container.vision_embedder.image_embed_calls == 8
    assert test_container.vision_embedder.image_batch_invocations == 2
    assert test_container.vision_embedder.unload_calls == 1

    hits = test_container.search_engine.search(SearchQuery(query="a guy in a suit", limit=3))
    assert {h.filename for h in hits} == {"suit_1.png", "suit_2.png", "suit_3.png"}
