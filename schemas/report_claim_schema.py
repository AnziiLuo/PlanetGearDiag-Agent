from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


ReportClaimType = Literal[
    "data_quality_claim",
    "context_claim",
    "evidence_claim",
    "hypothesis_claim",
    "confidence_claim",
    "limitation_claim",
    "recommendation_claim",
    "knowledge_claim",
    "final_conclusion_claim",
    "reasoning_trace",
]


ClaimStrength = Literal[
    "observation",
    "weak_support",
    "moderate_support",
    "strong_support",
    "refutation",
    "limitation",
    "recommendation",
]


ClaimValidationStatus = Literal[
    "unchecked",
    "supported",
    "partially_supported",
    "unsupported",
    "overclaim",
    "needs_citation",
]


RecommendationLevel = Literal[
    "level1_analysis",
    "level2_inspection",
    "level3_maintenance",
]


class ReportClaim(BaseModel):
    claim_id: str
    report_id: str
    section_id: str | None = None

    claim_type: ReportClaimType
    claim_text: str
    claim_strength: ClaimStrength = "observation"

    related_hypothesis_ids: list[str] = Field(default_factory=list)
    linked_evidence_ids: list[str] = Field(default_factory=list)
    linked_tool_call_ids: list[str] = Field(default_factory=list)
    linked_rag_claim_ids: list[str] = Field(default_factory=list)
    linked_citation_ids: list[str] = Field(default_factory=list)
    linked_artifact_ids: list[str] = Field(default_factory=list)

    confidence_level: str | None = None
    support_score: float | None = None

    recommendation_level: RecommendationLevel | None = None

    is_user_edited: bool = False
    validation_status: ClaimValidationStatus = "unchecked"
    validation_messages: list[str] = Field(default_factory=list)

    created_at: datetime
    updated_at: datetime | None = None
