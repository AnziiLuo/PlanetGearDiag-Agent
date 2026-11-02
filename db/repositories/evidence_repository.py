from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import EvidenceModel
from schemas.evidence_schema import EvidenceObject, EvidenceSupport


class EvidenceRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_many(self, items: list[EvidenceObject]) -> list[EvidenceObject]:
        models = [
            EvidenceModel(
                evidence_id=i.evidence_id,
                session_id=i.session_id,
                evidence_type=i.evidence_type,
                method=i.method,
                confidence_hint=i.confidence_hint,
                observed=i.observed,
                supports=[x.model_dump() for x in i.supports],
                refutes=[x.model_dump() for x in i.refutes],
                does_not_prove=i.does_not_prove,
                limitations=i.limitations,
                assumptions=i.assumptions,
                quality_flags=i.quality_flags,
                recommended_next_questions=i.recommended_next_questions,
            )
            for i in items
        ]
        self.db.add_all(models)
        self.db.commit()
        for m in models:
            self.db.refresh(m)
        return [self.to_schema(m) for m in models]

    def list_by_session(self, session_id: str) -> list[EvidenceObject]:
        rows = self.db.scalars(select(EvidenceModel).where(EvidenceModel.session_id == session_id)).all()
        return [self.to_schema(r) for r in rows]

    @staticmethod
    def to_schema(model: EvidenceModel) -> EvidenceObject:
        return EvidenceObject(
            evidence_id=model.evidence_id,
            session_id=model.session_id,
            evidence_type=model.evidence_type,
            method=model.method,
            confidence_hint=model.confidence_hint,
            observed=model.observed or {},
            supports=[EvidenceSupport.model_validate(x) for x in (model.supports or [])],
            refutes=[EvidenceSupport.model_validate(x) for x in (model.refutes or [])],
            does_not_prove=model.does_not_prove or [],
            limitations=model.limitations or [],
            assumptions=model.assumptions or [],
            quality_flags=model.quality_flags or [],
            recommended_next_questions=model.recommended_next_questions or [],
        )
