from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from schemas._enums import RAGPurpose


# 别名:与 ``RAGPurpose`` 等价,保留旧名给现有 import
RAGClaimType = RAGPurpose


class ApplicabilityAssessment(BaseModel):
    asset_type_match: bool | None = None
    operating_condition_match: bool | None = None
    method_match: bool | None = None
    signal_type_match: bool | None = None
    fault_type_match: bool | None = None

    applicability_score: float = 0.0
    mismatch_reasons: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class RAGClaim(BaseModel):
    rag_claim_id: str
    session_id: str | None = None
    agent_run_id: str | None = None
    agent_step_id: str | None = None

    claim_type: RAGClaimType
    claim_text: str

    source_document_ids: list[str] = Field(default_factory=list)
    source_chunk_ids: list[str] = Field(default_factory=list)
    source_card_ids: list[str] = Field(default_factory=list)

    related_evidence_ids: list[str] = Field(default_factory=list)
    related_hypothesis_ids: list[str] = Field(default_factory=list)
    related_skill_names: list[str] = Field(default_factory=list)

    applicability: ApplicabilityAssessment | None = None
    confidence: float | None = None

    limitations: list[str] = Field(default_factory=list)
    created_at: datetime
