"""Tests for pure visual semantic image search."""

from __future__ import annotations

from pathlib import Path

from sfs.container import SfsContainer
from sfs.core.types import SearchQuery


def test_pure_visual_search_ranks_expected_images_first(
    test_container: SfsContainer, sample_images_dir: dict[str, Path]
) -> None:
    summary = test_container.pipeline.index_directory(sample_images_dir["root"])
    assert summary["indexed"] == 3

    engine = test_container.search_engine
    norm = test_container.platform.normalize_path

    r_suit = engine.search(SearchQuery(query="picture of a guy in a suit"))
    assert r_suit and r_suit[0].path == norm(sample_images_dir["suit"])
    assert r_suit[0].similarity > 0.9

    r_sunset = engine.search(SearchQuery(query="orange sunset beach"))
    assert r_sunset and r_sunset[0].path == norm(sample_images_dir["sunset"])

    r_forest = engine.search(SearchQuery(query="green forest trees"))
    assert r_forest and r_forest[0].path == norm(sample_images_dir["forest"])
