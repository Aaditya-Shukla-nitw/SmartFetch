"""Tests for the separate Documents & OCR subsystem (extractors, chunker, WinRT OCR, hybrid RRF, isolation, API)."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import docx
import httpx
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from sfs.api.app import create_app
from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.docs.chunker import chunk_document, clean_text
from sfs.docs.extractors import WinRtOcrBackend, extract_document
from sfs.docs.types import ExtractedDocument, ExtractedPage
from tests.conftest import CountingVisionEmbedder


class MockTextEmbedder:
    """Fast deterministic 16-d text embedder for unit tests."""

    dim = 16

    def __init__(self) -> None:
        self.embed_doc_calls = 0
        self.unload_calls = 0
        self._ready = True

    @property
    def is_ready(self) -> bool:
        return self._ready

    def _vec(self, text: str) -> np.ndarray:
        t = text.lower()
        v = np.zeros(self.dim, dtype=np.float32)
        if any(k in t for k in ("electricity", "power", "utility", "bill", "kwh", "invoice")):
            v[0] = 1.0
        if any(k in t for k in ("physics", "marksheet", "semester", "cgpa", "grade", "exam")):
            v[1] = 1.0
        if any(k in t for k in ("flight", "boarding", "mumbai", "airline", "ticket")):
            v[2] = 1.0
        if float(np.linalg.norm(v)) < 1e-6:
            v[3] = 1.0
        return v / np.linalg.norm(v)

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        self.embed_doc_calls += 1
        return np.vstack([self._vec(t) for t in texts]).astype(np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        return self._vec(query)

    def unload(self) -> None:
        self.unload_calls += 1


def _make_doc_container(tmp_path: Path) -> SfsContainer:
    settings = Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models")
    return SfsContainer(
        settings=settings,
        vision_embedder=CountingVisionEmbedder(),
        text_embedder=MockTextEmbedder(),
    )


def _create_printed_image(path: Path, lines: list[str]) -> None:
    """Render clean high-contrast printed text onto a white PNG for real WinRT OCR testing."""
    img = Image.new("RGB", (900, 320), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 36)
    except OSError:
        font = ImageFont.load_default()
    y = 40
    for line in lines:
        draw.text((40, y), line, fill=(0, 0, 0), font=font)
        y += 64
    img.save(path)


def test_chunker_cleans_hyphens_and_adds_context_header() -> None:
    raw = "Monthly elec-\ntricity bill for May.\n\n\nTotal payable: INR 2450."
    assert "electricity" in clean_text(raw)

    doc = ExtractedDocument(
        doc_type="pdf",
        pages=[ExtractedPage(page_num=2, text=" ".join([f"word{i}" for i in range(400)]))],
    )
    chunks = chunk_document(doc, filename="Statement.pdf", max_words=200, overlap_words=40)
    assert len(chunks) >= 2
    assert chunks[0].page_num == 2
    assert chunks[0].embed_text.startswith("[Document: Statement.pdf | Page 2]\n")


def test_winrt_ocr_reads_printed_document_image(tmp_path: Path) -> None:
    ocr = WinRtOcrBackend()
    if not ocr.is_available:
        pytest.skip("Windows WinRT OCR not available on this host")

    scan_path = tmp_path / "receipt_scan.png"
    _create_printed_image(
        scan_path,
        [
            "INVOICE NUMBER INV88412",
            "Monthly Electricity Utility Bill",
            "Amount Due Rs 2450",
        ],
    )
    extracted = extract_document(scan_path, ocr_backend=ocr)
    assert extracted.doc_type == "image_ocr"
    assert extracted.ocr_pages == 1
    upper = extracted.full_text.upper()
    assert "INVOICE" in upper
    assert "88412" in upper or "ELECTRICITY" in upper


def test_hybrid_search_exact_id_semantic_meaning_and_photo_isolation(
    tmp_path: Path, sample_images_dir: dict[str, Path]
) -> None:
    container = _make_doc_container(tmp_path)
    try:
        docs_dir = tmp_path / "my_docs"
        docs_dir.mkdir()

        # 1. Plain text invoice with exact alphanumeric ID
        (docs_dir / "bill_may.txt").write_text(
            "Electricity Utility Statement\nInvoice Code: INV-88412\nTotal: 2450 INR\n",
            encoding="utf-8",
        )

        # 2. Word (.docx) college marksheet
        d = docx.Document()
        d.add_paragraph("Semester 4 Physics Marksheet")
        d.add_paragraph("Roll Number: CS2026-091 — Final CGPA 9.4")
        d.save(str(docs_dir / "sem4_marksheet.docx"))

        # 3. Flight ticket note
        (docs_dir / "trip.md").write_text(
            "# Boarding Pass\nIndiGo flight 6E-204 departing for Mumbai at 08:30.\n",
            encoding="utf-8",
        )

        summary = container.doc_pipeline.index_directory(docs_dir)
        assert summary["indexed"] == 3
        assert container.doc_repo.count_files() == 3

        # Isolation check: photo search index MUST still be completely empty!
        assert container.pipeline.get_status().total_indexed_files == 0

        # Exact ID lookup via FTS5 + exact-code boost
        hits_id = container.doc_search_engine.search("INV-88412", limit=5)
        assert len(hits_id) >= 1
        assert hits_id[0].filename == "bill_may.txt"
        assert "INV-88412" in hits_id[0].snippet

        # Semantic meaning lookup (query uses different words: "airline ticket" -> "Boarding Pass")
        hits_sem = container.doc_search_engine.search("airline ticket", limit=5)
        assert len(hits_sem) >= 1
        assert hits_sem[0].filename == "trip.md"

        # Now index photos separately and confirm doc count stays untouched at 3
        container.pipeline.index_directory(sample_images_dir["root"])
        assert container.pipeline.get_status().total_indexed_files == 3
        assert container.doc_repo.count_files() == 3
    finally:
        container.close()


@pytest.mark.asyncio
async def test_docs_api_endpoints_end_to_end(tmp_path: Path) -> None:
    container = _make_doc_container(tmp_path)
    docs_dir = tmp_path / "api_docs"
    docs_dir.mkdir()
    (docs_dir / "notes.txt").write_text(
        "Semester 4 Physics Exam Notes and formula sheet.\n", encoding="utf-8"
    )

    app = create_app(container=container, start_watcher=False, reconcile_on_start=False)
    app.state.container = container

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            r_add = await client.post(
                "/api/docs/roots",
                json={"path": str(docs_dir), "recursive": True, "index_immediately": True},
            )
            assert r_add.status_code == 200
            assert r_add.json()["summary"]["indexed"] == 1

            r_status = await client.get("/api/docs/status")
            assert r_status.status_code == 200
            assert r_status.json()["total_docs"] == 1

            r_search = await client.get("/api/docs/search", params={"q": "physics exam"})
            assert r_search.status_code == 200
            results = r_search.json()["results"]
            assert len(results) == 1
            file_id = results[0]["file_id"]

            r_detail = await client.get(f"/api/docs/{file_id}")
            assert r_detail.status_code == 200
            assert "formula sheet" in r_detail.json()["full_text"]

            # Create a real 1-page PDF via Pillow with clear text, index it, and verify PNG preview renders cleanly
            pdf_path = docs_dir / "sample_bill.pdf"
            img = Image.new("RGB", (900, 320), color=(255, 255, 255))
            draw = ImageDraw.Draw(img)
            try:
                font = ImageFont.truetype("arial.ttf", 36)
            except OSError:
                font = ImageFont.load_default()
            draw.text((40, 80), "INVOICE INV-55555", fill=(0, 0, 0), font=font)
            img.save(pdf_path, "PDF")

            r_reindex = await client.post(
                "/api/docs/roots",
                json={"path": str(docs_dir), "recursive": True, "index_immediately": True},
            )
            assert r_reindex.status_code == 200
            pdf_rec = container.doc_repo.get_file_by_path(
                container.platform.normalize_path(pdf_path)
            )
            assert pdf_rec is not None
            r_prev = await client.get(f"/api/docs/{pdf_rec['id']}/preview", params={"page": 1})
            assert r_prev.status_code == 200
            assert r_prev.headers["content-type"] == "image/png"
            assert r_prev.content.startswith(b"\x89PNG")
    finally:
        container.close()


def test_doc_reconcile_move_rename_delete_and_root_gc(tmp_path: Path) -> None:
    """Moving/renaming a doc updates path with ZERO re-embedding; deleting prunes chunks/FTS/vectors."""
    container = _make_doc_container(tmp_path)
    embedder: MockTextEmbedder = container.text_embedder  # type: ignore[assignment]
    try:
        docs_dir = tmp_path / "sync_docs"
        docs_dir.mkdir()
        sub_dir = docs_dir / "Archive"
        sub_dir.mkdir()

        f1 = docs_dir / "may_bill.txt"
        f1.write_text("Electricity Utility Invoice INV-99100\nAmount: 1850 INR\n", encoding="utf-8")
        f2 = docs_dir / "temp_note.txt"
        f2.write_text("Temporary grocery list: milk, bread, coffee.\n", encoding="utf-8")

        summary = container.doc_pipeline.index_directory(docs_dir)
        assert summary["indexed"] == 2
        initial_embed_calls = embedder.embed_doc_calls
        assert container.doc_repo.count_chunks() == 2

        # Move + rename f1 into Archive/, and delete f2 on disk
        moved_f1 = sub_dir / "electricity_may_archived.txt"
        f1.rename(moved_f1)
        f2.unlink()

        rec = container.doc_pipeline.reconcile_all_roots()
        assert rec["moved"] == 1
        assert rec["deleted"] == 1
        assert rec["indexed"] == 0
        # Zero re-embedding happened for the moved/renamed document!
        assert embedder.embed_doc_calls == initial_embed_calls

        # Search still finds the moved file at its NEW path, and deleted file is completely gone
        hits = container.doc_search_engine.search("INV-99100")
        assert len(hits) == 1
        assert hits[0].filename == "electricity_may_archived.txt"
        assert container.doc_repo.count_files() == 1
        assert container.doc_repo.count_chunks() == 1

        # Removing the root garbage-collects all remaining files and chunks
        roots = container.doc_root_repo.list_roots()
        assert len(roots) == 1
        assert container.doc_pipeline.remove_root(roots[0].id) is True
        assert container.doc_repo.count_files() == 0
        assert container.doc_repo.count_chunks() == 0
    finally:
        container.close()


def test_corrupt_pdf_docx_headers_filters_and_filename_boost(tmp_path: Path) -> None:
    """Corrupt PDFs don't crash indexing; DOCX headers, doc_type filters, and filename boost all work."""
    container = _make_doc_container(tmp_path)
    try:
        docs_dir = tmp_path / "edge_docs"
        docs_dir.mkdir()

        # 1. Corrupt PDF (invalid bytes) — should fail gracefully without blocking other files
        (docs_dir / "broken.pdf").write_bytes(b"NOT_A_REAL_PDF_FILE_12345")

        # 2. DOCX with key code stored inside the document HEADER
        d = docx.Document()
        d.sections[0].header.paragraphs[0].text = "CONFIDENTIAL HEADER CODE: HDR-7721"
        d.add_paragraph("Semester 4 Physics laboratory report.")
        d.save(str(docs_dir / "physics_report.docx"))

        # 3. Plain text file whose filename carries a strong hint ("aadhaar_details.txt")
        (docs_dir / "aadhaar_details.txt").write_text(
            "Government identity card record number 1234-5678-9012.\n", encoding="utf-8"
        )

        summary = container.doc_pipeline.index_directory(docs_dir)
        assert summary["failed"] == 1
        assert summary["indexed"] == 2

        # Header code inside DOCX ranks #1 with hybrid match
        hdr_hits = container.doc_search_engine.search("HDR-7721")
        assert len(hdr_hits) >= 1
        assert hdr_hits[0].filename == "physics_report.docx"
        assert hdr_hits[0].match_kind == "hybrid"

        # Filename match finds aadhaar_details.txt even though "aadhaar" isn't in the body text
        fn_hits = container.doc_search_engine.search("aadhaar")
        assert len(fn_hits) >= 1
        assert fn_hits[0].filename == "aadhaar_details.txt"

        # doc_type filter restricts results cleanly
        docx_only = container.doc_search_engine.search("physics", doc_type="docx")
        assert all(h.doc_type == "docx" for h in docx_only) and len(docx_only) == 1
        pdf_only = container.doc_search_engine.search("physics", doc_type="pdf")
        assert pdf_only == []
    finally:
        container.close()


def test_multi_word_query_drops_single_word_fts_noise(tmp_path: Path) -> None:
    """Regression: 3+ word queries must not return unrelated docs matching only 1 prefix word."""
    container = _make_doc_container(tmp_path)
    try:
        docs_dir = tmp_path / "noise_docs"
        docs_dir.mkdir()

        # Unrelated textbook (orthogonal semantic vector) that only matches "smart*" via "smartphones"
        (docs_dir / "networking_textbook.txt").write_text(
            "Utility power grid ISPs provide mobile access to our smartphones and routers.\n",
            encoding="utf-8",
        )
        # Real matching document that mentions multiple query terms
        (docs_dir / "smart_fetch_brochure.txt").write_text(
            "Smart Fetch lets you search local files at the speed of thought.\n",
            encoding="utf-8",
        )

        summary = container.doc_pipeline.index_directory(docs_dir)
        assert summary["indexed"] == 2

        hits = container.doc_search_engine.search(
            "smart fetch search at the speed of thought"
        )
        names = [h.filename for h in hits]
        assert "smart_fetch_brochure.txt" in names
        assert "networking_textbook.txt" not in names
    finally:
        container.close()


def test_winrt_ocr_timeout_returns_empty_instead_of_hanging(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression: a stalled WinRT OCR call must time out cleanly instead of hanging forever."""
    import asyncio
    import time

    ocr = WinRtOcrBackend(timeout_seconds=0.15)
    ocr._checked = True
    ocr._available = True

    async def _stalled_recognize(_png_bytes: bytes) -> str:
        await asyncio.sleep(5.0)
        return "never"

    monkeypatch.setattr(ocr, "_recognize_png_bytes_async", _stalled_recognize)

    t0 = time.monotonic()
    result = ocr.ocr_image(Image.new("RGB", (200, 100), color=(255, 255, 255)))
    elapsed = time.monotonic() - t0

    assert result == ""
    assert elapsed < 2.0, f"Expected quick timeout, took {elapsed:.2f}s"
