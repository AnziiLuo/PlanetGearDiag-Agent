from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


ChunkType = Literal[
    "abstract",
    "section",
    "method",
    "formula",
    "result",
    "limitation",
    "case",
    "table",
    "figure_caption",
    "reference",
    "generic",
]


class DocumentChunk(BaseModel):
    chunk_id: str
    document_id: str

    chunk_type: ChunkType = "generic"
    section_title: str | None = None
    text: str

    token_count: int | None = None
    page_start: int | None = None
    page_end: int | None = None

    metadata: dict[str, object] = Field(default_factory=dict)

    embedding_id: str | None = None
    bm25_indexed: bool = False

    created_at: datetime
