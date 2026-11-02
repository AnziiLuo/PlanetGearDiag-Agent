from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ReportAuditLogModel


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ReportAuditRepository:
    def __init__(self, db: Session):
        self.db = db

    def log_event(
        self,
        event_type: str,
        actor: str | None = None,
        report_id: str | None = None,
        review_id: str | None = None,
        payload: dict | None = None,
    ) -> ReportAuditLogModel:
        model = ReportAuditLogModel(
            audit_id=f"RAUD_{uuid4().hex[:16]}",
            report_id=report_id,
            review_id=review_id,
            event_type=event_type,
            actor=actor,
            payload=payload or {},
            created_at=_utcnow_naive(),
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return model

    def list_by_report(self, report_id: str) -> list[ReportAuditLogModel]:
        rows = self.db.scalars(
            select(ReportAuditLogModel)
            .where(ReportAuditLogModel.report_id == report_id)
            .order_by(ReportAuditLogModel.created_at.asc())
        ).all()
        return list(rows)

    def list_by_review(self, review_id: str) -> list[ReportAuditLogModel]:
        rows = self.db.scalars(
            select(ReportAuditLogModel)
            .where(ReportAuditLogModel.review_id == review_id)
            .order_by(ReportAuditLogModel.created_at.asc())
        ).all()
        return list(rows)
