"""Tests for fast JPEG extraction, tiny-icon skip, batching, exact & dHash near-dup skip, and recall."""

from __future__ import annotations

import shutil
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

from sfs.container import SfsContainer
from sfs.core.types import SearchQuery
from sfs.ingestion.extractors import compute_dhash, dhash_hamming_distance
from sfs.storage.db import Database
from sfs.storage.repositories import (
    FileLinkPayload,
    FileRepository,
    NewContentPayload,
    SearchRepository,
)


def _distinct_pattern_image(seed: int) -> Image.Image:
    """Create a visually distinct structured image with a unique 64-bit dHash."""
    rng = np.random.default_rng(seed)
    # 12x12 random luminance blocks upscaled -> distinct dHash per seed
    grid = rng.integers(30, 230, size=(8, 9, 3), dtype=np.uint8)
    return Image.fromarray(grid, mode="RGB").resize((360, 240), Image.Resampling.NEAREST)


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
    assert rec.dhash is not None


def test_batching_dedup_and_single_unload(
    test_container: SfsContainer, sample_images_dir: dict[str, Path], tmp_path: Path
) -> None:
    folder = tmp_path / "mixed"
    folder.mkdir()

    # 7 visually distinct images + 3 exact copies of suit image = 10 files, 8 unique contents
    for i in range(7):
        _distinct_pattern_image(100 + i).save(folder / f"scene_{i}.png")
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


def test_dhash_near_duplicate_whatsapp_copy_skips_vision_ai(
    test_container: SfsContainer, tmp_path: Path
) -> None:
    folder = tmp_path / "whatsapp_dupes"
    folder.mkdir()

    # Build a rich high-res original photo with shapes/gradients
    orig = Image.new("RGB", (1200, 800), color=(25, 35, 65))
    draw = ImageDraw.Draw(orig)
    draw.rectangle([100, 100, 550, 700], fill=(220, 140, 60))
    draw.ellipse([620, 150, 1100, 650], fill=(50, 190, 140))

    orig_path = folder / "IMG_ORIGINAL.jpg"
    orig.save(orig_path, format="JPEG", quality=95)

    # Simulate a WhatsApp-compressed & resized copy (completely different SHA-256!)
    wa_copy = orig.resize((800, 533), Image.Resampling.BILINEAR)
    wa_path = folder / "IMG_WHATSAPP_COPY.jpg"
    wa_copy.save(wa_path, format="JPEG", quality=62)

    assert dhash_hamming_distance(compute_dhash(orig), compute_dhash(wa_copy)) <= 4

    summary = test_container.pipeline.index_directory(folder, batch_size=16)
    assert summary["indexed"] == 2
    assert summary["near_duplicates"] == 1
    # Vision AI ran ONLY ONCE — the WhatsApp copy reused the original content_id!
    assert test_container.vision_embedder.image_embed_calls == 1
    assert test_container.file_repo.get_counts() == {"files": 2, "contents": 1}


def test_two_stage_binary_f16_matches_float32_top10_recall(tmp_path: Path) -> None:
    """Verify two-stage bit[512] + float16 rerank achieves >= 98% top-10 recall on clustered vectors."""
    rng = np.random.default_rng(42)
    n_vecs, dim = 500, 512
    # Build 20 realistic semantic clusters (25 images each, mimicking real photo categories)
    centroids = rng.standard_normal((20, dim)).astype(np.float32)
    centroids /= np.linalg.norm(centroids, axis=1, keepdims=True)
    raw_list: list[np.ndarray] = []
    for c_idx in range(20):
        for _ in range(25):
            noise = rng.standard_normal(dim).astype(np.float32)
            noise /= np.linalg.norm(noise)
            v = centroids[c_idx] + 0.65 * noise
            v /= np.linalg.norm(v)
            raw_list.append(v)
    raw = np.vstack(raw_list)

    db = Database(tmp_path / "recall.db", vision_dim=dim, vision_model_id="test-512")
    try:
        file_repo = FileRepository(db)
        search_repo = SearchRepository(db)

        contents = [
            NewContentPayload(
                content_hash=f"hash_{i:04d}",
                dhash=i,
                size_bytes=1024,
                width=400,
                height=300,
                vision_embedding=raw[i],
            )
            for i in range(n_vecs)
        ]
        links = [
            FileLinkPayload(
                root_id=None,
                path=f"C:\\Test\\img_{i:04d}.jpg",
                parent_dir="C:\\Test",
                filename=f"img_{i:04d}.jpg",
                ext=".jpg",
                size_bytes=1024,
                mtime_ns=1_700_000_000_000_000_000,
                volume_id=1,
                file_index=i + 1,
                content_hash=f"hash_{i:04d}",
            )
            for i in range(n_vecs)
        ]
        file_repo.commit_batch(contents, links)

        overlaps: list[float] = []
        for c_idx in range(10):
            q_noise = rng.standard_normal(dim).astype(np.float32)
            q_noise /= np.linalg.norm(q_noise)
            query = centroids[c_idx] + 0.20 * q_noise
            query /= np.linalg.norm(query)

            exact_top10 = set((np.argsort(-(raw @ query))[:10] + 1).tolist())
            hits = search_repo.knn_vision(query, k=10, candidate_pool=150)
            approx_top10 = {h["content_id"] for h in hits}
            overlaps.append(len(exact_top10 & approx_top10) / 10.0)

        avg_recall = sum(overlaps) / len(overlaps)
        assert avg_recall >= 0.98, f"Expected >= 0.98 top-10 recall, got {avg_recall:.2f}"
    finally:
        db.close()


def test_user_temp_and_tmp_subfolders_are_indexed_while_appdata_is_excluded(
    test_container: SfsContainer, tmp_path: Path
) -> None:
    """Regression: personal Downloads/temp and tmp folders must be indexed; AppData stays excluded."""
    downloads = tmp_path / "Downloads"
    temp_dir = downloads / "temp"
    tmp_dir = downloads / "tmp"
    appdata_dir = downloads / "AppData" / "Local" / "Temp"
    temp_dir.mkdir(parents=True)
    tmp_dir.mkdir(parents=True)
    appdata_dir.mkdir(parents=True)

    p_temp = temp_dir / "box.png"
    p_tmp = tmp_dir / "poster.png"
    p_appdata = appdata_dir / "system_cache.png"
    _distinct_pattern_image(201).save(p_temp)
    _distinct_pattern_image(202).save(p_tmp)
    _distinct_pattern_image(203).save(p_appdata)

    summary = test_container.pipeline.index_directory(downloads)
    assert summary["indexed"] == 2
    norm = test_container.platform.normalize_path
    assert test_container.file_repo.get_by_path(norm(p_temp)) is not None
    assert test_container.file_repo.get_by_path(norm(p_tmp)) is not None
    assert test_container.file_repo.get_by_path(norm(p_appdata)) is None
