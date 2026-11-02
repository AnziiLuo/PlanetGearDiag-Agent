from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ReportValidationModel
from schemas.report_validation_schema import ReportValidationResult


class ReportValidationRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, result: ReportValidationResult) -> ReportValidationResult:
        model = ReportValidationModel(
            validation_result_id=result.validation_result_id,
            report_id=result.report_id,
            status=result.status,
            issue_count=result.issue_count,
            high_issue_count=result.high_issue_count,
            medium_issue_count=result.medium_issue_count,
            low_issue_count=result.low_issue_count,
            faithfulness_score=result.faithfulness_score,
            citation_coverage_score=result.citation_coverage_score,
            evidence_coverage_score=result.evidence_coverage_score,
            confidence_language_score=result.confidence_language_score,
            validation_json=result.model_dump(mode="json"),
            created_at=result.created_at,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, validation_result_id: str) -> ReportValidationResult | None:
        model = self.db.get(ReportValidationModel, validation_result_id)
        return self.to_schema(model) if model else None

    def get_latest_by_report(self, report_id: str) -> ReportValidationResult | None:
        rows = self.db.scalars(
            select(ReportValidationModel)
            .where(ReportValidationModel.report_id == report_id)
            .order_by(ReportValidationModel.created_at.desc())
        ).first()
        return self.to_schema(rows) if rows else None

    def list_by_report(self, report_id: str) -> list[ReportValidationResult]:
        rows = self.db.scalars(
            select(ReportValidationModel)
            .where(ReportValidationModel.report_id == report_id)
            .order_by(ReportValidationModel.created_at.desc())
        ).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(model: ReportValidationModel) -> ReportValidationResult:
        return ReportValidationResult.model_validate(model.validation_json)
