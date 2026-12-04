"""Protocol for pluggable visual-text embedding models (MobileCLIP / CLIP / SigLIP)."""

from __future__ import annotations

from typing import Protocol, Sequence
import numpy as np
from PIL import Image


class VisionEmbedder(Protocol):
    """Maps images and natural-language queries into a shared visual vector space."""

    @property
    def model_id(self) -> str:
        ...

    @property
    def dim(self) -> int:
        ...

    def embed_images(self, images: Sequence[Image.Image]) -> list[np.ndarray]:
        ...

    def embed_query_text(self, query: str) -> np.ndarray:
        ...
