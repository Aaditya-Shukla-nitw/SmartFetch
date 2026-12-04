"""Zero-data-leakage contracts for Phase 2 LLM folder taxonomy + local embedding routing.

Privacy invariant:
- External/local LLMs ONLY ever receive `SafeFolderSummary` + user natural-language instruction.
- Raw images, PDF contents, OCR text, and PII NEVER cross the `TaxonomyProvider` boundary.
- File-to-folder routing is executed 100% locally by comparing `FolderSemanticSpec` embeddings
  against `vec_image` and `vec_text`.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol
from pydantic import BaseModel, Field


class SafeFolderSummary(BaseModel):
    """Aggregate, PII-free statistics safe to share with a local or remote LLM."""

    total_files: int
    extension_counts: dict[str, int] = Field(default_factory=dict)
    existing_subfolders: list[str] = Field(default_factory=list)
    date_span_years: list[int] = Field(default_factory=list)


class FolderSemanticSpec(BaseModel):
    """Target folder specification whose prompts are embedded locally into CLIP & E5 spaces."""

    folder_rel_path: str = Field(..., description="Relative target folder, e.g. 'Personal/Identity_Docs'")
    visual_prompts: list[str] = Field(
        default_factory=list,
        description="Prompts embedded via VisionEmbedder to match images visually",
    )
    text_prompts: list[str] = Field(
        default_factory=list,
        description="Prompts embedded via TextEmbedder to match PDFs and OCR text",
    )
    allowed_file_types: list[str] | None = None
    constraints: dict[str, Any] = Field(default_factory=dict)


class MoveAction(BaseModel):
    file_id: int
    src_path: str
    dst_path: str
    op_type: Literal["move", "rename", "mkdir"] = "move"
    confidence: float = 0.0
    reason: str = ""


class MovePlan(BaseModel):
    batch_id: str
    instruction: str
    status: Literal["preview", "applied", "rolled_back"] = "preview"
    proposed_folders: list[FolderSemanticSpec] = Field(default_factory=list)
    actions: list[MoveAction] = Field(default_factory=list)
    unsorted_file_ids: list[int] = Field(default_factory=list)


class TaxonomyProvider(Protocol):
    """Optional local (Ollama) or remote LLM adapter generating folder specs from safe summaries."""

    def propose_taxonomy(
        self, instruction: str, summary: SafeFolderSummary
    ) -> list[FolderSemanticSpec]:
        ...
