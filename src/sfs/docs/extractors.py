"""Document text extraction (pypdfium2, python-docx, plain text) and Windows Native OCR (WinRT)."""

from __future__ import annotations

import asyncio
import io
import logging
import threading
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageOps

from sfs.docs.types import ExtractedDocument, ExtractedPage

logger = logging.getLogger(__name__)


class OcrBackend(Protocol):
    @property
    def is_available(self) -> bool: ...

    def ocr_image(self, image: Image.Image) -> str: ...


class WinRtOcrBackend:
    """Zero-download OCR using Windows 10/11 built-in Windows.Media.Ocr engine."""

    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self._lock = threading.Lock()
        self._checked = False
        self._available = False
        self.timeout_seconds = max(0.05, float(timeout_seconds))

    @property
    def is_available(self) -> bool:
        if not self._checked:
            with self._lock:
                if not self._checked:
                    try:
                        from winrt.windows.media.ocr import OcrEngine

                        engine = OcrEngine.try_create_from_user_profile_languages()
                        self._available = engine is not None
                    except Exception:
                        self._available = False
                    self._checked = True
        return self._available

    @staticmethod
    async def _recognize_png_bytes_async(png_bytes: bytes) -> str:
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            return ""

        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream.get_output_stream_at(0))
        writer.write_bytes(png_bytes)
        await writer.store_async()
        await writer.flush_async()
        writer.detach_stream()

        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()
        result = await engine.recognize_async(bitmap)

        # Join recognized lines with newlines to preserve reading order
        lines = [line.text for line in result.lines] if getattr(result, "lines", None) else []
        if lines:
            return "\n".join(lines).strip()
        return (result.text or "").strip()

    def ocr_image(self, image: Image.Image) -> str:
        if not self.is_available:
            return ""
        # Improve WinRT OCR accuracy on small screenshots by upscaling 2x,
        # while capping huge images to WinRT's safe ceiling.
        img = image.convert("RGB")
        if max(img.width, img.height) < 700:
            img = img.resize((img.width * 2, img.height * 2), Image.Resampling.LANCZOS)
        max_dim = 2600
        if max(img.width, img.height) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        png_bytes = buf.getvalue()

        timeout = self.timeout_seconds

        def _run_in_fresh_loop() -> str:
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(
                    asyncio.wait_for(self._recognize_png_bytes_async(png_bytes), timeout=timeout)
                )
            finally:
                loop.close()

        # Run WinRT OCR on a dedicated daemon thread with a hard join timeout so
        # neither an active caller event loop nor a stalled WinRT COM call can hang indexing.
        result_holder: list[str] = []
        error_holder: list[BaseException] = []

        def _worker() -> None:
            try:
                result_holder.append(_run_in_fresh_loop())
            except BaseException as exc:
                error_holder.append(exc)

        t = threading.Thread(target=_worker, name="sfs-winrt-ocr", daemon=True)
        t.start()
        t.join(timeout=timeout + 1.0)
        if t.is_alive():
            logger.warning("WinRT OCR timed out after %.1fs; skipping OCR for this image.", timeout)
            return ""
        if error_holder:
            if isinstance(error_holder[0], (TimeoutError, asyncio.TimeoutError)):
                logger.warning("WinRT OCR timed out after %.1fs; skipping OCR for this image.", timeout)
                return ""
            raise error_holder[0]
        return result_holder[0] if result_holder else ""


def extract_pdf(
    path: Path,
    ocr_backend: OcrBackend | None = None,
    *,
    pdf_ocr_min_chars: int = 30,
    max_pages: int | None = 60,
) -> ExtractedDocument:
    """Extract PDF page-by-page using pypdfium2; auto-fallback to OCR only on scanned pages."""
    import pypdfium2 as pdfium

    pages: list[ExtractedPage] = []
    doc = pdfium.PdfDocument(str(path))
    try:
        num_pages = len(doc)
        limit = num_pages if (max_pages is None or max_pages <= 0) else min(num_pages, max_pages)
        for idx in range(limit):
            page = doc[idx]
            try:
                textpage = page.get_textpage()
                try:
                    raw_text = (textpage.get_text_bounded() or "").strip()
                finally:
                    textpage.close()

                used_ocr = False
                if len(raw_text) < pdf_ocr_min_chars and ocr_backend and ocr_backend.is_available:
                    # Render scanned page at ~144 DPI (scale=2.0) and run OCR
                    bitmap = page.render(scale=2.0)
                    try:
                        pil_img = bitmap.to_pil()
                    finally:
                        bitmap.close()
                    ocr_text = ocr_backend.ocr_image(pil_img)
                    if len(ocr_text) > len(raw_text):
                        raw_text = ocr_text
                        used_ocr = True

                pages.append(ExtractedPage(page_num=idx + 1, text=raw_text, used_ocr=used_ocr))
            finally:
                page.close()
    finally:
        doc.close()

    return ExtractedDocument(doc_type="pdf", pages=pages)


def extract_docx(path: Path) -> ExtractedDocument:
    """Extract headers, paragraphs, tables, and footers from a Word (.docx) document."""
    import docx

    d = docx.Document(str(path))
    parts: list[str] = []
    seen_hf: set[str] = set()
    for section in d.sections:
        for hf in (section.header, section.footer):
            if hf is not None:
                for p in hf.paragraphs:
                    t = p.text.strip()
                    if t and t not in seen_hf:
                        seen_hf.add(t)
                        parts.append(t)
    for p in d.paragraphs:
        t = p.text.strip()
        if t:
            parts.append(t)
    for table in d.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return ExtractedDocument(
        doc_type="docx",
        pages=[ExtractedPage(page_num=1, text="\n".join(parts), used_ocr=False)],
    )


def extract_pptx(path: Path) -> ExtractedDocument:
    """Extract slide text from a PowerPoint (.pptx) presentation using Python's built-in zip/xml."""
    import re
    import xml.etree.ElementTree as ET
    import zipfile

    pages: list[ExtractedPage] = []
    with zipfile.ZipFile(str(path), "r") as zf:
        slide_names = [
            name
            for name in zf.namelist()
            if name.startswith("ppt/slides/slide") and name.endswith(".xml")
        ]

        def _slide_index(name: str) -> int:
            m = re.search(r"slide(\d+)\.xml$", name)
            return int(m.group(1)) if m else 0

        for slide_num, name in enumerate(sorted(slide_names, key=_slide_index), start=1):
            xml_bytes = zf.read(name)
            root = ET.fromstring(xml_bytes)
            texts = [
                elem.text.strip()
                for elem in root.iter()
                if elem.tag.endswith("}t") and elem.text and elem.text.strip()
            ]
            pages.append(ExtractedPage(page_num=slide_num, text=" ".join(texts), used_ocr=False))

    if not pages:
        pages = [ExtractedPage(page_num=1, text="", used_ocr=False)]
    return ExtractedDocument(doc_type="pptx", pages=pages)


def extract_plain_text(path: Path, *, max_chars: int = 400_000) -> ExtractedDocument:
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        text = fh.read(max_chars)
    return ExtractedDocument(
        doc_type="text",
        pages=[ExtractedPage(page_num=1, text=text, used_ocr=False)],
    )


def extract_ocr_image(path: Path, ocr_backend: OcrBackend | None) -> ExtractedDocument:
    if ocr_backend is None or not ocr_backend.is_available:
        return ExtractedDocument(doc_type="image_ocr", pages=[ExtractedPage(page_num=1, text="", used_ocr=False)])
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img)
        text = ocr_backend.ocr_image(img)
    return ExtractedDocument(
        doc_type="image_ocr",
        pages=[ExtractedPage(page_num=1, text=text, used_ocr=True)],
    )


def extract_document(
    path: Path,
    ocr_backend: OcrBackend | None = None,
    *,
    pdf_ocr_min_chars: int = 30,
    max_pages: int | None = 60,
) -> ExtractedDocument:
    ext = path.suffix.lower()
    if ext == ".pdf":
        return extract_pdf(
            path,
            ocr_backend=ocr_backend,
            pdf_ocr_min_chars=pdf_ocr_min_chars,
            max_pages=max_pages,
        )
    if ext == ".docx":
        return extract_docx(path)
    if ext == ".pptx":
        return extract_pptx(path)
    if ext in {".txt", ".md", ".csv", ".tsv", ".json", ".log"}:
        return extract_plain_text(path)
    return extract_ocr_image(path, ocr_backend=ocr_backend)
