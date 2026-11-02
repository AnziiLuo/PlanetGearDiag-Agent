from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ReportExportModel
from schemas.report_export_schema import ReportExportRecord


class ReportExportRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, record: ReportExportRecord) -> ReportExportRecord:
        model = ReportExportModel(
            export_id=record.export_id,
            report_id=record.report_id,
            format=record.format,
            file_uri=record.file_uri,
            file_size_bytes=record.file_size_bytes,
            content_type=record.content_type,
            warnings=list(record.warnings or []),
            created_at=record.created_at,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, export_id: str) -> ReportExportRecord | None:
        model = self.db.get(ReportExportModel, export_id)
        return self.to_schema(model) if model else None

    def list_by_report(self, report_id: str) -> list[ReportExportRecord]:
        rows = self.db.scalars(
            select(ReportExportModel)
            .where(ReportExportModel.report_id == report_id)
            .order_by(ReportExportModel.created_at.desc())
        ).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(model: ReportExportModel) -> ReportExportRecord:
        return ReportExportRecord(
            export_id=model.export_id,
            report_id=model.report_id,
            format=model.format,
            file_uri=model.file_uri,
            file_size_bytes=model.file_size_bytes,
            content_type=model.content_type,
            created_at=model.created_at,
            warnings=list(model.warnings or []),
        )
