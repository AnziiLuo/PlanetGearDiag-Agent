from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


VerificationStatus = Literal[
    "supported",
    "partially_supported",
    "unsupported",
    "contradicted",
    "insufficient_context",
]


class ClaimVerificationResult(BaseModel):
    verification_id: str
    claim_text: str

    status: VerificationStatus

    supporting_source_ids: list[str] = Field(default_factory=list)
    contradicting_source_ids: list[str] = Field(default_factory=list)

    explanation: str = ""
    confidence: float = 0.0

    warnings: list[str] = Field(default_factory=list)
    rag_claim_id: str | None = None
    created_at: datetime
