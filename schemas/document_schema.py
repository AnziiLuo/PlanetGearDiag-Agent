from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


DocumentType = Literal[
    "paper",
    "review",
    "method_note",
    "manual",
    "standard",
    "case_record",
    "maintenance_record",
    "dataset_description",
    "unknown",
]


SourceType = Literal[
    "journal",
    "conference",
    "arxiv",
    "manual",
    "internal",
    "standard",
    "unknown",
]


EvidenceLevel = Literal[
    "simulation",
    "lab_seeded_fault",
    "industrial_case",
    "review",
    "manual",
    "unknown",
]


ParseStatus = Literal["pending", "parsed", "failed"]
# 阶段六 b: NotebookLM 后端不会本地切 chunk / 嵌入,引入 ``not_applicable`` 表示"不适用"
ChunkStatus = Literal["pending", "chunked", "failed", "not_applicable"]
EmbeddingStatus = Literal["pending", "embedded", "failed", "not_applicable"]


class DocumentMetadata(BaseModel):
    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    url: str | None = None

    document_type: DocumentType = "unknown"
    source_type: SourceType = "unknown"

    asset_types: list[str] = Field(default_factory=list)
    fault_types: list[str] = Field(default_factory=list)
    methods: list[str] = Field(default_factory=list)
    signal_types: list[str] = Field(default_factory=list)
    operating_conditions: list[str] = Field(default_factory=list)
    gear_config_tags: list[str] = Field(default_factory=list)

    evidence_level: EvidenceLevel = "unknown"

    notes: str | None = None


class DocumentRecord(BaseModel):
    document_id: str
    filename: str
    file_uri: str
    file_hash: str
    document_type: DocumentType

    metadata: DocumentMetadata
    parse_status: ParseStatus = "pending"
    chunk_status: ChunkStatus = "pending"
    embedding_status: EmbeddingStatus = "pending"

    page_count: int | None = None

    created_at: datetime
    updated_at: datetime | None = None
