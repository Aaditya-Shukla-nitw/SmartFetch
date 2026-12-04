"""Visual-text embedding model abstractions."""

from sfs.models.base import VisionEmbedder
from sfs.models.vision_clip import MobileClipVisionEmbedder

__all__ = ["VisionEmbedder", "MobileClipVisionEmbedder"]
