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


def test_high_scoring_top_hit_does_not_drop_valid_secondary_matches(tmp_path: Path) -> None:
    """Regression: a strong #1 hit must not chop off valid matches above min_similarity."""
    import numpy as np

    from sfs.config import Settings
    from sfs.platform.windows import WindowsPlatformAdapter
    from sfs.search.engine import SearchEngine
    from sfs.storage.db import Database
    from sfs.storage.repositories import (
        FileLinkPayload,
        FileRepository,
        NewContentPayload,
        SearchRepository,
    )

    dim = 512
    q_vec = np.zeros(dim, dtype=np.float32)
    q_vec[0] = 1.0

    def _vec_with_cos(cos_sim: float, orth_idx: int) -> np.ndarray:
        v = np.zeros(dim, dtype=np.float32)
        v[0] = cos_sim
        v[orth_idx] = float(np.sqrt(max(0.0, 1.0 - cos_sim * cos_sim)))
        return v

    class _FixedQueryEmbedder:
        def embed_query_text(self, text: str) -> np.ndarray:
            return q_vec

    settings = Settings(data_dir=tmp_path)
    db = Database(tmp_path / "cutoff.db", vision_dim=dim, vision_model_id="test-512")
    try:
        file_repo = FileRepository(db)
        search_repo = SearchRepository(db)
        platform = WindowsPlatformAdapter()

        # 0.95 strong top match, 0.24 valid secondary match (>0.07 below top), 0.05 noise
        specs = [
            ("strong.png", "h1", _vec_with_cos(0.95, 1), 1),
            ("secondary.png", "h2", _vec_with_cos(0.24, 2), 2),
            ("noise.png", "h3", _vec_with_cos(0.05, 3), 3),
        ]
        contents = [
            NewContentPayload(
                content_hash=h,
                dhash=idx,
                size_bytes=2048,
                width=400,
                height=400,
                vision_embedding=vec,
            )
            for _, h, vec, idx in specs
        ]
        links = [
            FileLinkPayload(
                root_id=None,
                path=f"C:\\Test\\{name}",
                parent_dir="C:\\Test",
                filename=name,
                ext=".png",
                size_bytes=2048,
                mtime_ns=1_700_000_000_000_000_000,
                volume_id=1,
                file_index=idx,
                content_hash=h,
            )
            for name, h, _, idx in specs
        ]
        file_repo.commit_batch(contents, links)

        engine = SearchEngine(
            platform=platform,
            file_repo=file_repo,
            search_repo=search_repo,
            vision_embedder=_FixedQueryEmbedder(),  # type: ignore[arg-type]
            candidate_pool=settings.binary_candidate_pool,
            min_similarity=settings.vision_min_similarity,
            relative_dropoff=settings.vision_relative_dropoff,
        )
        results = engine.search(SearchQuery(query="logo", limit=10))
        names = [r.filename for r in results]
        assert names == ["strong.png", "secondary.png"], f"Unexpected results: {names}"
    finally:
        db.close()
