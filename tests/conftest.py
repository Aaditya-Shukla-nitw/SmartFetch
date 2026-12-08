"""Shared synthetic visual image fixtures and counting vision embedder."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Sequence

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PIL import Image

from sfs.config import Settings
from sfs.container import SfsContainer


def _solid_band_image(top_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]) -> Image.Image:
    arr = np.zeros((320, 480, 3), dtype=np.uint8)
    arr[:160, :, :] = top_rgb
    arr[160:, :, :] = bot_rgb
    return Image.fromarray(arr, mode="RGB")


@pytest.fixture()
def sample_images_dir(tmp_path: Path) -> dict[str, Path]:
    corpus = tmp_path / "images"
    corpus.mkdir(parents=True, exist_ok=True)

    # Distinct visual color & spatial patterns (distinct 64-bit dHashes) with generic filenames
    sunset = corpus / "DSC_001.png"
    arr_sun = np.zeros((320, 480, 3), dtype=np.uint8)
    arr_sun[:160, :, :] = (240, 130, 50)
    arr_sun[160:, :, :] = (20, 90, 195)
    # Horizontal gradient so dHash is non-zero and distinct
    arr_sun[:, :, 0] = np.clip(arr_sun[:, :, 0].astype(np.int16) + np.linspace(-30, 30, 480, dtype=np.int16), 0, 255).astype(np.uint8)
    Image.fromarray(arr_sun, mode="RGB").save(sunset)

    suit = corpus / "DSC_002.png"
    arr_suit = np.full((320, 480, 3), (30, 30, 38), dtype=np.uint8)
    arr_suit[40:280, 160:320, :] = (15, 15, 22)
    arr_suit[60:140, 210:270, :] = (55, 55, 65)
    Image.fromarray(arr_suit, mode="RGB").save(suit)

    forest = corpus / "DSC_003.png"
    arr_for = np.full((320, 480, 3), (25, 145, 40), dtype=np.uint8)
    for x in range(0, 480, 60):
        arr_for[:, x : x + 25, 1] = 195
    Image.fromarray(arr_for, mode="RGB").save(forest)

    return {"root": corpus, "sunset": sunset, "suit": suit, "forest": forest}


class CountingVisionEmbedder:
    """Deterministic 16-d visual mock embedder tracking calls, batches, and unloads."""

    dim = 16
    model_id = "mock-mobileclip-16d"

    def __init__(self) -> None:
        self.image_embed_calls = 0
        self.image_batch_invocations = 0
        self.unload_calls = 0

    def embed_images(self, images: Sequence[Image.Image]) -> list[np.ndarray]:
        self.image_batch_invocations += 1
        self.image_embed_calls += len(images)
        vecs: list[np.ndarray] = []
        for im in images:
            arr = np.asarray(im.convert("RGB"), dtype=np.float32)
            r, g, b = arr.mean(axis=(0, 1))
            v = np.zeros(self.dim, dtype=np.float32)
            if r > 100 and b > 100:
                v[0] = 1.0  # sunset ocean
            elif r < 60 and g < 60 and b < 60:
                v[1] = 1.0  # dark suit
            elif g > r and g > b:
                v[2] = 1.0  # green forest
            else:
                v[3] = 1.0
            v /= np.linalg.norm(v)
            vecs.append(v)
        return vecs

    def embed_query_text(self, query: str) -> np.ndarray:
        q = query.lower()
        v = np.zeros(self.dim, dtype=np.float32)
        if any(k in q for k in ("sunset", "beach", "ocean")):
            v[0] = 1.0
        elif any(k in q for k in ("suit", "tuxedo", "formal", "guy")):
            v[1] = 1.0
        elif any(k in q for k in ("forest", "trees", "green", "nature")):
            v[2] = 1.0
        else:
            v[3] = 1.0
        v /= np.linalg.norm(v)
        return v

    def unload_image_encoder(self) -> None:
        self.unload_calls += 1


class NoOpOcrBackend:
    """Fast offline OCR stub so unit/UI tests never invoke live Windows COM WinRT OCR."""

    @property
    def is_available(self) -> bool:
        return False

    def ocr_image(self, image) -> str:
        return ""


@pytest.fixture()
def test_container(tmp_path: Path) -> SfsContainer:
    data_dir = tmp_path / ".sfs_test_data"
    settings = Settings(
        data_dir=data_dir,
        models_dir=data_dir / "models",
        vision_dim=16,
        delete_grace_seconds=0.25,
        watcher_debounce_seconds=0.10,
    )
    container = SfsContainer(
        settings=settings,
        vision_embedder=CountingVisionEmbedder(),
        ocr_backend=NoOpOcrBackend(),
    )
    yield container
    container.close()
