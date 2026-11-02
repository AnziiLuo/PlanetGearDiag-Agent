from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ValidationRecordModel
from schemas.parameter_schema import ValidationRecord


class ValidationRecordRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_many(self, items: list[ValidationRecord]) -> list[ValidationRecord]:
        rows = [
            ValidationRecordModel(
                validation_record_id=item.validation_record_id,
                agent_run_id=item.agent_run_id,
                step_index=item.step_index,
                rule_name=item.rule_name,
                status=item.status,
                message=item.message,
            )
            for item in items
        ]
        self.db.add_all(rows)
        self.db.commit()
        for row in rows:
            self.db.refresh(row)
        return [self.to_schema(row) for row in rows]

    def list_by_run(self, agent_run_id: str) -> list[ValidationRecord]:
        rows = self.db.scalars(
            select(ValidationRecordModel).where(ValidationRecordModel.agent_run_id == agent_run_id).order_by(ValidationRecordModel.step_index)
        ).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: ValidationRecordModel) -> ValidationRecord:
        return ValidationRecord(
            validation_record_id=row.validation_record_id,
            agent_run_id=row.agent_run_id,
            step_index=row.step_index,
            rule_name=row.rule_name,
            status=row.status,
            message=row.message,
            created_at=row.created_at.isoformat() if row.created_at else None,
        )
