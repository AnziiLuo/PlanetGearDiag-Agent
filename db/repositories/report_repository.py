from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ReportModel
from schemas.report_schema import ReportRecord


class ReportRepository:
    def __init__(self, db: Session):
        self.db = db

    def _payload(self, record: ReportRecord) -> dict:
        return {
            "session_id": record.session_id,
            "agent_run_id": record.agent_run_id,
            "report_type": record.report_type,
            "template_name": record.template_name,
            "title": record.title,
            "status": record.status,
            "language": record.language,
            "version": record.version,
            "parent_report_id": record.parent_report_id,
            "section_ids": list(record.section_ids),
            "claim_ids": list(record.claim_ids),
            "export_ids": list(record.export_ids),
            "validation_result_id": record.validation_result_id,
            "review_id": record.review_id,
            "report_json": record.model_dump(mode="json"),
            "created_at": record.created_at,
            "updated_at": record.updated_at,
            "finalized_at": record.finalized_at,
        }

    def create(self, record: ReportRecord) -> ReportRecord:
        model = ReportModel(report_id=record.report_id, **self._payload(record))
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def update(self, record: ReportRecord) -> ReportRecord:
        model = self.db.get(ReportModel, record.report_id)
        if model is None:
            return self.create(record)
        for key, value in self._payload(record).items():
            setattr(model, key, value)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, report_id: str) -> ReportRecord | None:
        model = self.db.get(ReportModel, report_id)
        return self.to_schema(model) if model else None

    def list_by_session(self, session_id: str) -> list[ReportRecord]:
        rows = self.db.scalars(
            select(ReportModel).where(ReportModel.session_id == session_id).order_by(ReportModel.created_at.desc())
        ).all()
        return [self.to_schema(row) for row in rows]

    def delete(self, report_id: str) -> bool:
        model = self.db.get(ReportModel, report_id)
        if model is None:
            return False
        self.db.delete(model)
        self.db.commit()
        return True

    @staticmethod
    def to_schema(model: ReportModel) -> ReportRecord:
        payload = dict(model.report_json or {})
        payload.update(
            {
                "report_id": model.report_id,
                "session_id": model.session_id,
                "agent_run_id": model.agent_run_id,
                "report_type": model.report_type,
                "template_name": model.template_name,
                "title": model.title,
                "status": model.status,
                "language": model.language,
                "version": model.version,
                "parent_report_id": model.parent_report_id,
                "section_ids": list(model.section_ids or []),
                "claim_ids": list(model.claim_ids or []),
                "export_ids": list(model.export_ids or []),
                "validation_result_id": model.validation_result_id,
                "review_id": model.review_id,
                "created_at": model.created_at,
                "updated_at": model.updated_at,
                "finalized_at": model.finalized_at,
            }
        )
        return ReportRecord.model_validate(payload)
