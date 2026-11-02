from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import AnalysisResultModel
from schemas.analysis_schema import AnalysisResult, SignalSelection


class AnalysisResultRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert(self, item: AnalysisResult, cache_key: str | None = None) -> AnalysisResult:
        row = self.db.get(AnalysisResultModel, item.analysis_result_id)
        payload = {
            "session_id": item.session_id,
            "signal_id": item.signal_id,
            "skill_name": item.skill_name,
            "diagnostic_question": item.diagnostic_question,
            "signal_selection": item.signal_selection.model_dump(),
            "summary": item.summary,
            "peak_table_id": item.peak_table_id,
            "artifact_ids": item.artifact_ids,
            "cache_key": cache_key,
        }
        if row is None:
            row = AnalysisResultModel(analysis_result_id=item.analysis_result_id, **payload)
            self.db.add(row)
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def get(self, analysis_result_id: str) -> AnalysisResult | None:
        row = self.db.get(AnalysisResultModel, analysis_result_id)
        return self.to_schema(row) if row else None

    def list_by_session(self, session_id: str) -> list[AnalysisResult]:
        rows = self.db.scalars(select(AnalysisResultModel).where(AnalysisResultModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    def get_by_cache_key(self, session_id: str, cache_key: str) -> AnalysisResult | None:
        row = self.db.scalars(
            select(AnalysisResultModel).where(
                AnalysisResultModel.session_id == session_id,
                AnalysisResultModel.cache_key == cache_key,
            )
        ).first()
        return self.to_schema(row) if row else None

    @staticmethod
    def to_schema(row: AnalysisResultModel) -> AnalysisResult:
        return AnalysisResult(
            analysis_result_id=row.analysis_result_id,
            session_id=row.session_id,
            signal_id=row.signal_id,
            skill_name=row.skill_name,
            diagnostic_question=row.diagnostic_question,
            signal_selection=SignalSelection.model_validate(row.signal_selection or {}),
            summary=row.summary or {},
            peak_table_id=row.peak_table_id,
            artifact_ids=row.artifact_ids or [],
            created_at=row.created_at,
        )
