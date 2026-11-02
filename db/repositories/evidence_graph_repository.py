from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from core.ids import new_edge_id
from db.models import EvidenceGraphEdgeModel
from schemas.hypothesis_schema import EvidenceHypothesisEdge


class EvidenceGraphRepository:
    def __init__(self, db: Session):
        self.db = db

    def replace_for_evidence(self, session_id: str, evidence_id: str, edges: list[EvidenceHypothesisEdge]) -> list[EvidenceHypothesisEdge]:
        self.db.execute(
            delete(EvidenceGraphEdgeModel).where(
                EvidenceGraphEdgeModel.session_id == session_id,
                EvidenceGraphEdgeModel.source_type == "evidence",
                EvidenceGraphEdgeModel.source_id == evidence_id,
            )
        )
        models = [
            EvidenceGraphEdgeModel(
                edge_id=item.edge_id,
                session_id=item.session_id,
                source_type=item.source_type,
                source_id=item.source_id,
                target_type=item.target_type,
                target_id=item.target_id,
                relation=item.relation,
                weight=item.weight,
                rationale=item.rationale,
            )
            for item in edges
        ]
        self.db.add_all(models)
        self.db.commit()
        return [self.to_schema(model) for model in models]

    def add_edge(
        self,
        *,
        session_id: str,
        source_type: str,
        source_id: str,
        target_type: str,
        target_id: str,
        relation: str,
        weight: float = 0.0,
        rationale: str = "",
    ) -> EvidenceHypothesisEdge:
        model = EvidenceGraphEdgeModel(
            edge_id=new_edge_id(),
            session_id=session_id,
            source_type=source_type,
            source_id=source_id,
            target_type=target_type,
            target_id=target_id,
            relation=relation,
            weight=weight,
            rationale=rationale,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def list_by_session(self, session_id: str) -> list[EvidenceHypothesisEdge]:
        rows = self.db.scalars(select(EvidenceGraphEdgeModel).where(EvidenceGraphEdgeModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: EvidenceGraphEdgeModel) -> EvidenceHypothesisEdge:
        return EvidenceHypothesisEdge(
            edge_id=row.edge_id,
            session_id=row.session_id,
            source_type=row.source_type,
            source_id=row.source_id,
            target_type=row.target_type,
            target_id=row.target_id,
            relation=row.relation,
            weight=row.weight,
            rationale=row.rationale,
            created_at=row.created_at,
        )
