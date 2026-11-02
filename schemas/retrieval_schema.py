from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from schemas._enums import RAGPurpose


# 别名:与 ``RAGPurpose`` 等价,保留旧名给现有 import
RetrievalPurpose = RAGPurpose


RetrievalMode = Literal["vector", "bm25", "hybrid", "card", "case", "formula"]


ItemType = Literal["chunk", "knowledge_card", "case_card", "formula_card"]


class RetrievalQuery(BaseModel):
    query_id: str
    session_id: str | None = None
    agent_run_id: str | None = None
    agent_step_id: str | None = None

    purpose: RetrievalPurpose
    query_text: str
    expanded_queries: list[str] = Field(default_factory=list)

    metadata_filters: dict[str, object] = Field(default_factory=dict)
    top_k: int = 8

    created_at: datetime


class RetrievedItem(BaseModel):
    item_id: str
    item_type: ItemType
    document_id: str | None = None
    chunk_id: str | None = None
    card_id: str | None = None

    text: str = ""
    metadata: dict[str, object] = Field(default_factory=dict)

    vector_score: float | None = None
    bm25_score: float | None = None
    hybrid_score: float | None = None
    rerank_score: float | None = None
    applicability_score: float | None = None

    final_score: float = 0.0


class RetrievalResult(BaseModel):
    query_id: str
    purpose: RetrievalPurpose
    items: list[RetrievedItem] = Field(default_factory=list)
    retrieval_mode: RetrievalMode = "hybrid"
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime
