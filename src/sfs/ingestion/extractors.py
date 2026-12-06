"""Fast image thumbnail extractor with 64-bit dHash perceptual fingerprinting."""

from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

from sfs.config import Settings
from sfs.core.types import ImageExtractionResult

_UINT64_MASK = (1 << 64) - 1
_INT64_SIGN_BIT = 1 << 63


def compute_dhash(image: Image.Image) -> int:
    """Compute a 64-bit perceptual difference hash (dHash) in < 0.5 ms using Pillow + NumPy.

    Returns a signed 64-bit integer suitable for direct storage in SQLite INTEGER columns.
    """
    small = image.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.int16)
    diff = (arr[:, 1:] > arr[:, :-1]).reshape(-1)
    bits = 0
    for i, flag in enumerate(diff):
        if flag:
            bits |= 1 << i
    # Convert unsigned 64-bit value to signed int64 for SQLite INTEGER compatibility
    if bits >= _INT64_SIGN_BIT:
        bits -= 1 << 64
    return bits


def dhash_hamming_distance(a: int, b: int) -> int:
    """Return the number of differing bits (0..64) between two 64-bit dHash values."""
    return ((a ^ b) & _UINT64_MASK).bit_count()


class ImageExtractor:
    """Decodes images quickly into compact 384px RGB thumbnails + 64-bit dHash."""

    VISUAL_MAX_DIM = 384

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def extract(self, path: Path) -> ImageExtractionResult:
        size = path.stat().st_size
        if size < self.settings.min_image_bytes:
            return ImageExtractionResult(skipped_reason="below_min_bytes")

        with Image.open(path) as raw_img:
            orig_w, orig_h = raw_img.size
            if orig_w < self.settings.min_image_width or orig_h < self.settings.min_image_height:
                return ImageExtractionResult(
                    width=orig_w,
                    height=orig_h,
                    skipped_reason="below_min_dimensions",
                )
            if raw_img.format == "JPEG" and max(orig_w, orig_h) > self.VISUAL_MAX_DIM:
                raw_img.draft("RGB", (self.VISUAL_MAX_DIM, self.VISUAL_MAX_DIM))

            transposed = ImageOps.exif_transpose(raw_img)
            exif_swapped = (transposed.size[0] < transposed.size[1]) != (orig_w < orig_h)
            width, height = (orig_h, orig_w) if exif_swapped else (orig_w, orig_h)
            rgb = transposed.convert("RGB")

        if max(rgb.size) > self.VISUAL_MAX_DIM:
            rgb.thumbnail((self.VISUAL_MAX_DIM, self.VISUAL_MAX_DIM), Image.Resampling.BILINEAR)

        dhash = compute_dhash(rgb)
        return ImageExtractionResult(width=width, height=height, dhash=dhash, thumbnail=rgb)
