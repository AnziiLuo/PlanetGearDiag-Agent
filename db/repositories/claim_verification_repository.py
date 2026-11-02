from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ClaimVerificationModel
from schemas.claim_verification_schema import ClaimVerificationResult


class ClaimVerificationRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, result: ClaimVerificationResult) -> ClaimVerificationResult:
        model = ClaimVerificationModel(
            verification_id=result.verification_id,
            rag_claim_id=result.rag_claim_id,
            claim_text=result.claim_text,
            status=result.status,
            explanation=result.explanation,
            confidence=result.confidence,
            supporting_source_ids=list(result.supporting_source_ids),
            contradicting_source_ids=list(result.contradicting_source_ids),
            warnings=list(result.warnings),
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, verification_id: str) -> ClaimVerificationResult | None:
        model = self.db.get(ClaimVerificationModel, verification_id)
        if model is None:
            return None
        return self.to_schema(model)

    def list_by_claim(self, rag_claim_id: str) -> list[ClaimVerificationResult]:
        rows = self.db.scalars(
            select(ClaimVerificationModel).where(ClaimVerificationModel.rag_claim_id == rag_claim_id)
        ).all()
        return [self.to_schema(r) for r in rows]

    @staticmethod
    def to_schema(model: ClaimVerificationModel) -> ClaimVerificationResult:
        return ClaimVerificationResult(
            verification_id=model.verification_id,
            claim_text=model.claim_text,
            status=model.status,  # type: ignore[arg-type]
            supporting_source_ids=list(model.supporting_source_ids or []),
            contradicting_source_ids=list(model.contradicting_source_ids or []),
            explanation=model.explanation,
            confidence=model.confidence,
            warnings=list(model.warnings or []),
            rag_claim_id=model.rag_claim_id,
            created_at=model.created_at,
        )
