from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CitationRecord(BaseModel):
    citation_id: str

    source_document_id: str
    source_chunk_id: str | None = None
    source_card_id: str | None = None

    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    url: str | None = None
    doi: str | None = None

    cited_text_preview: str | None = None
    citation_context: str | None = None

    rag_claim_id: str | None = None
    session_id: str | None = None

    created_at: datetime
