"""Fast image thumbnail extractor with JPEG draft() decoding and EXIF orientation fix."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageOps

from sfs.config import Settings
from sfs.core.types import ImageExtractionResult


class ImageExtractor:
    """Decodes images quickly into compact 384px RGB thumbnails for visual embedding."""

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

        return ImageExtractionResult(width=width, height=height, thumbnail=rgb)
