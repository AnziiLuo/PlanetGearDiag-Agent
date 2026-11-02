from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from db.models import ContradictionModel
from schemas.hypothesis_schema import ContradictionRecord


class ContradictionRepository:
    def __init__(self, db: Session):
        self.db = db

    def replace_for_session(self, session_id: str, items: list[ContradictionRecord]) -> list[ContradictionRecord]:
        self.db.execute(delete(ContradictionModel).where(ContradictionModel.session_id == session_id))
        models = [
            ContradictionModel(
                contradiction_id=item.contradiction_id,
                session_id=item.session_id,
                hypothesis_id=item.hypothesis_id,
                evidence_id=item.evidence_id,
                rule_name=item.rule_name,
                severity=item.severity,
                message=item.message,
            )
            for item in items
        ]
        self.db.add_all(models)
        self.db.commit()
        return [self.to_schema(model) for model in models]

    def list_by_session(self, session_id: str) -> list[ContradictionRecord]:
        rows = self.db.scalars(select(ContradictionModel).where(ContradictionModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: ContradictionModel) -> ContradictionRecord:
        return ContradictionRecord(
            contradiction_id=row.contradiction_id,
            session_id=row.session_id,
            hypothesis_id=row.hypothesis_id,
            evidence_id=row.evidence_id,
            rule_name=row.rule_name,
            severity=row.severity,
            message=row.message,
            created_at=row.created_at,
        )
