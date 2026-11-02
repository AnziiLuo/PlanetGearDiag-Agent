from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import HypothesisModel
from schemas.hypothesis_schema import HypothesisState


class HypothesisRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert(self, item: HypothesisState) -> HypothesisState:
        row = self.db.get(HypothesisModel, item.hypothesis_id)
        payload = {
            "session_id": item.session_id,
            "name": item.name,
            "description": item.description,
            "prior": item.prior,
            "current_score": item.current_score,
            "confidence_level": item.confidence_level,
            "supporting_evidence_ids": item.supporting_evidence_ids,
            "contradicting_evidence_ids": item.contradicting_evidence_ids,
            "missing_evidence": item.missing_evidence,
            "alternative_explanations": item.alternative_explanations,
            "assumptions": item.assumptions,
            "next_best_questions": item.next_best_questions,
            "score_breakdown": item.score_breakdown,
            "status": item.status,
        }
        if row is None:
            row = HypothesisModel(hypothesis_id=item.hypothesis_id, **payload)
            self.db.add(row)
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def list_by_session(self, session_id: str) -> list[HypothesisState]:
        rows = self.db.scalars(select(HypothesisModel).where(HypothesisModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    def get_by_name(self, session_id: str, name: str) -> HypothesisState | None:
        row = self.db.scalars(
            select(HypothesisModel).where(HypothesisModel.session_id == session_id, HypothesisModel.name == name)
        ).first()
        return self.to_schema(row) if row else None

    @staticmethod
    def to_schema(row: HypothesisModel) -> HypothesisState:
        return HypothesisState(
            hypothesis_id=row.hypothesis_id,
            session_id=row.session_id,
            name=row.name,
            description=row.description,
            prior=row.prior,
            current_score=row.current_score,
            confidence_level=row.confidence_level,
            supporting_evidence_ids=row.supporting_evidence_ids or [],
            contradicting_evidence_ids=row.contradicting_evidence_ids or [],
            missing_evidence=row.missing_evidence or [],
            alternative_explanations=row.alternative_explanations or [],
            assumptions=row.assumptions or [],
            next_best_questions=row.next_best_questions or [],
            score_breakdown=row.score_breakdown or {},
            status=row.status,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
