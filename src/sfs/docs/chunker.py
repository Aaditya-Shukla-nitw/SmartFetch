"""Text cleanup and paragraph-aware overlapping chunker for documents & OCR."""

from __future__ import annotations

import re

from sfs.docs.types import ExtractedDocument, TextChunk

_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z])-\s*\n\s*([A-Za-z])")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def clean_text(raw: str) -> str:
    """Fix common OCR/PDF line-break artifacts without altering IDs or numbers."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _HYPHEN_BREAK_RE.sub(r"\1\2", text)
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    text = _MULTI_SPACE_RE.sub(" ", text)
    return text.strip()


def _split_long_paragraph(words: list[str], max_words: int, overlap_words: int) -> list[str]:
    step = max(1, max_words - overlap_words)
    out: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + max_words)
        out.append(" ".join(words[start:end]))
        if end >= len(words):
            break
        start += step
    return out


def chunk_document(
    doc: ExtractedDocument,
    filename: str,
    *,
    max_words: int = 280,
    overlap_words: int = 40,
) -> list[TextChunk]:
    """Split a document into paragraph-aware overlapping chunks with [Document | Page] headers."""
    chunks: list[TextChunk] = []
    global_idx = 0

    for page in doc.pages:
        cleaned = clean_text(page.text)
        if not cleaned:
            continue

        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
        if not paragraphs:
            continue

        page_segments: list[str] = []
        buf_words: list[str] = []

        for para in paragraphs:
            p_words = para.split()
            if not p_words:
                continue

            # If adding this paragraph fits inside max_words, keep it intact
            if len(buf_words) + len(p_words) <= max_words:
                buf_words.extend(p_words)
                continue

            # Flush current buffer first
            if buf_words:
                page_segments.append(" ".join(buf_words))
                tail = buf_words[-overlap_words:] if overlap_words > 0 else []
            else:
                tail = []

            # If the paragraph itself is longer than max_words, window-split it cleanly
            if len(p_words) > max_words:
                combined = tail + p_words
                sub_segs = _split_long_paragraph(combined, max_words, overlap_words)
                page_segments.extend(sub_segs[:-1])
                buf_words = sub_segs[-1].split() if sub_segs else []
            else:
                buf_words = tail + p_words

        if buf_words:
            page_segments.append(" ".join(buf_words))

        header = f"[Document: {filename} | Page {page.page_num}]\n"
        for seg in page_segments:
            seg = seg.strip()
            if not seg:
                continue
            chunks.append(
                TextChunk(
                    page_num=page.page_num,
                    chunk_index=global_idx,
                    text=seg,
                    embed_text=header + seg,
                )
            )
            global_idx += 1

    return chunks
