from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ReportClaimModel
from schemas.report_claim_schema import ReportClaim


class ReportClaimRepository:
    def __init__(self, db: Session):
        self.db = db

    def _payload(self, claim: ReportClaim) -> dict:
        return {
            "report_id": claim.report_id,
            "section_id": claim.section_id,
            "claim_type": claim.claim_type,
            "claim_text": claim.claim_text,
            "claim_strength": claim.claim_strength,
            "claim_json": claim.model_dump(mode="json"),
            "validation_status": claim.validation_status,
            "confidence_level": claim.confidence_level,
            "support_score": claim.support_score,
            "is_user_edited": claim.is_user_edited,
            "created_at": claim.created_at,
            "updated_at": claim.updated_at,
        }

    def create(self, claim: ReportClaim) -> ReportClaim:
        model = ReportClaimModel(claim_id=claim.claim_id, **self._payload(claim))
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def create_many(self, claims: list[ReportClaim]) -> list[ReportClaim]:
        if not claims:
            return []
        models = [ReportClaimModel(claim_id=c.claim_id, **self._payload(c)) for c in claims]
        self.db.add_all(models)
        self.db.commit()
        for m in models:
            self.db.refresh(m)
        return [self.to_schema(m) for m in models]

    def update(self, claim: ReportClaim) -> ReportClaim:
        model = self.db.get(ReportClaimModel, claim.claim_id)
        if model is None:
            return self.create(claim)
        for key, value in self._payload(claim).items():
            setattr(model, key, value)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, claim_id: str) -> ReportClaim | None:
        model = self.db.get(ReportClaimModel, claim_id)
        return self.to_schema(model) if model else None

    def list_by_report(self, report_id: str) -> list[ReportClaim]:
        rows = self.db.scalars(
            select(ReportClaimModel)
            .where(ReportClaimModel.report_id == report_id)
            .order_by(ReportClaimModel.created_at.asc())
        ).all()
        return [self.to_schema(row) for row in rows]

    def list_by_section(self, section_id: str) -> list[ReportClaim]:
        rows = self.db.scalars(
            select(ReportClaimModel).where(ReportClaimModel.section_id == section_id)
        ).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(model: ReportClaimModel) -> ReportClaim:
        payload = dict(model.claim_json or {})
        payload.update(
            {
                "claim_id": model.claim_id,
                "report_id": model.report_id,
                "section_id": model.section_id,
                "claim_type": model.claim_type,
                "claim_text": model.claim_text,
                "claim_strength": model.claim_strength,
                "validation_status": model.validation_status,
                "confidence_level": model.confidence_level,
                "support_score": model.support_score,
                "is_user_edited": model.is_user_edited,
                "created_at": model.created_at,
                "updated_at": model.updated_at,
            }
        )
        return ReportClaim.model_validate(payload)
