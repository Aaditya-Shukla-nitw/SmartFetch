"""Image ingestion pipeline and fast thumbnail extractor."""

from sfs.ingestion.extractors import ImageExtractor
from sfs.ingestion.pipeline import IndexingPipeline

__all__ = ["ImageExtractor", "IndexingPipeline"]
