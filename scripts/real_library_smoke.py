"""Read-only real-library sampler & smoke tester (3 random indexed images + 2 random indexed docs)."""

from __future__ import annotations

import argparse
import os
import random
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from sfs.config import Settings  # noqa: E402


@dataclass(frozen=True)
class RealSample:
    images: list[Path]
    docs: list[Path]
    seed: int
    db_path: Path


def _existing_sample(rng: random.Random, candidates: list[str], count: int) -> list[Path]:
    shuffled = list(candidates)
    rng.shuffle(shuffled)
    picked: list[Path] = []
    for raw in shuffled:
        p = Path(raw)
        if p.is_file():
            picked.append(p)
            if len(picked) >= count:
                break
    return picked


def sample_real_files(
    n_images: int = 3,
    n_docs: int = 2,
    *,
    seed: int | None = None,
    db_path: Path | None = None,
) -> RealSample:
    """Randomly sample n_images + n_docs from the user's already-indexed SmartVault DB (read-only)."""
    resolved_db = db_path or Settings().db_path
    actual_seed = seed if seed is not None else int(time.time() * 1000) % 1_000_000
    rng = random.Random(actual_seed)

    if not resolved_db.is_file():
        return RealSample(images=[], docs=[], seed=actual_seed, db_path=resolved_db)

    uri = f"{resolved_db.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        img_rows = conn.execute(
            "SELECT path FROM files WHERE status = 'indexed'"
        ).fetchall()
        # Prefer actual document files (pdf/docx/txt/md/csv) over OCR-only images when sampling docs
        doc_rows = conn.execute(
            """
            SELECT df.path, dc.doc_type
            FROM doc_files df
            JOIN doc_contents dc ON dc.id = df.content_id
            WHERE df.status = 'indexed' AND dc.char_count > 0
            """
        ).fetchall()
    finally:
        conn.close()

    img_paths = [r[0] for r in img_rows]
    preferred_docs = [r[0] for r in doc_rows if (r[1] or "").lower() not in ("image", "ocr")]
    fallback_docs = [r[0] for r in doc_rows if (r[1] or "").lower() in ("image", "ocr")]

    picked_images = _existing_sample(rng, img_paths, n_images)
    picked_docs = _existing_sample(rng, preferred_docs, n_docs)
    if len(picked_docs) < n_docs:
        picked_docs.extend(_existing_sample(rng, fallback_docs, n_docs - len(picked_docs)))

    return RealSample(
        images=picked_images,
        docs=picked_docs,
        seed=actual_seed,
        db_path=resolved_db,
    )


def _query_from_filename(path: Path) -> str:
    tokens = [
        tok
        for tok in re.split(r"[^A-Za-z0-9]+", path.stem)
        if len(tok) >= 3 and not tok.isdigit()
    ]
    return " ".join(tokens[:4]) if tokens else path.stem


def run_smoke(
    *,
    n_images: int = 3,
    n_docs: int = 2,
    seed: int | None = None,
    image_query: str = "outdoor photo",
    verify_search: bool = True,
) -> int:
    sample = sample_real_files(n_images=n_images, n_docs=n_docs, seed=seed)
    print(f"Real library DB: {sample.db_path} (seed={sample.seed})")
    if not sample.images and not sample.docs:
        print("No indexed files found in your local SmartVault library yet.")
        return 1

    print(f"\nSampled {len(sample.images)} images:")
    for p in sample.images:
        size_kb = p.stat().st_size / 1024.0
        print(f"  [IMG] {p.name} ({p.parent.name}, {size_kb:.1f} KB)")

    print(f"\nSampled {len(sample.docs)} documents:")
    for p in sample.docs:
        size_kb = p.stat().st_size / 1024.0
        print(f"  [DOC] {p.name} ({p.parent.name}, {size_kb:.1f} KB)")

    if not verify_search:
        return 0

    from sfs.container import SfsContainer
    from sfs.core.types import SearchQuery

    container = SfsContainer(settings=Settings())
    try:
        print("\nReal-query verification (100% local):")
        all_ok = True
        for doc_path in sample.docs:
            q = _query_from_filename(doc_path)
            t0 = time.perf_counter()
            hits = container.doc_search_engine.search(q, limit=10)
            ms = (time.perf_counter() - t0) * 1000.0
            rank = next(
                (i + 1 for i, h in enumerate(hits) if Path(h.path).resolve() == doc_path.resolve()),
                None,
            )
            status = f"FOUND rank #{rank}" if rank else f"not in top {len(hits)}"
            print(f"  Doc query {q!r} -> {len(hits)} hits in {ms:.0f} ms ({status})")
            if not hits:
                all_ok = False

        if sample.images:
            t0 = time.perf_counter()
            img_hits = container.search_engine.search(SearchQuery(query=image_query, limit=5))
            ms = (time.perf_counter() - t0) * 1000.0
            top_name = Path(img_hits[0].path).name if img_hits else "none"
            print(f"  Image query {image_query!r} -> {len(img_hits)} hits in {ms:.0f} ms (top: {top_name})")
            if not img_hits:
                all_ok = False

        return 0 if all_ok else 1
    finally:
        container.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sample 3 random real images + 2 random real docs and run local smoke checks.")
    parser.add_argument("--images", type=int, default=3, help="Number of random indexed images (default: 3)")
    parser.add_argument("--docs", type=int, default=2, help="Number of random indexed documents (default: 2)")
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed to repeat a pick")
    parser.add_argument("--image-query", type=str, default="outdoor photo", help="Visual query to test")
    parser.add_argument("--sample-only", action="store_true", help="Only print the 5 sampled files without running search")
    args = parser.parse_args(argv)
    return run_smoke(
        n_images=args.images,
        n_docs=args.docs,
        seed=args.seed,
        image_query=args.image_query,
        verify_search=not args.sample_only,
    )


if __name__ == "__main__":
    raise SystemExit(main())
