"""Text cleanup and context-aware overlapping chunker for documents & OCR."""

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


def chunk_document(
    doc: ExtractedDocument,
    filename: str,
    *,
    max_words: int = 280,
    overlap_words: int = 40,
) -> list[TextChunk]:
    """Split a document into overlapping page-aware chunks with [Document | Page] context headers."""
    chunks: list[TextChunk] = []
    global_idx = 0
    step = max(1, max_words - overlap_words)

    for page in doc.pages:
        cleaned = clean_text(page.text)
        if not cleaned:
            continue

        words = cleaned.split()
        if not words:
            continue

        start = 0
        while start < len(words):
            end = min(len(words), start + max_words)
            chunk_text = " ".join(words[start:end]).strip()
            if chunk_text:
                header = f"[Document: {filename} | Page {page.page_num}]\n"
                chunks.append(
                    TextChunk(
                        page_num=page.page_num,
                        chunk_index=global_idx,
                        text=chunk_text,
                        embed_text=header + chunk_text,
                    )
                )
                global_idx += 1
            if end >= len(words):
                break
            start += step

    return chunks
