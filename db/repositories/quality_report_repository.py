from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import QualityReportModel
from schemas.quality_schema import (
    DataQualitySummary,
    MissingValueQuality,
    SamplingQuality,
    SaturationQuality,
    SpeedVariationQuality,
    StationarityQuality,
    TachometerQuality,
)


class QualityReportRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert(self, item: DataQualitySummary) -> DataQualitySummary:
        row = self.db.get(QualityReportModel, item.quality_report_id)
        payload = {
            "session_id": item.session_id,
            "signal_id": item.signal_id,
            "overall_quality": item.overall_quality,
            "sampling": item.sampling.model_dump(),
            "missing": item.missing.model_dump(),
            "saturation": item.saturation.model_dump(),
            "stationarity": item.stationarity.model_dump(),
            "speed_variation": item.speed_variation.model_dump(),
            "tachometer": item.tachometer.model_dump(),
            "recommended_analysis_domain": item.recommended_analysis_domain,
            "global_warnings": item.global_warnings,
            "contraindications": item.contraindications,
        }
        if row is None:
            row = QualityReportModel(quality_report_id=item.quality_report_id, **payload)
            self.db.add(row)
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def get_by_session(self, session_id: str) -> list[DataQualitySummary]:
        rows = self.db.scalars(select(QualityReportModel).where(QualityReportModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    def get_by_signal(self, session_id: str, signal_id: str) -> DataQualitySummary | None:
        row = self.db.scalars(
            select(QualityReportModel).where(
                QualityReportModel.session_id == session_id,
                QualityReportModel.signal_id == signal_id,
            )
        ).first()
        return self.to_schema(row) if row else None

    @staticmethod
    def to_schema(row: QualityReportModel) -> DataQualitySummary:
        return DataQualitySummary(
            quality_report_id=row.quality_report_id,
            session_id=row.session_id,
            signal_id=row.signal_id,
            overall_quality=row.overall_quality,
            sampling=SamplingQuality.model_validate(row.sampling or {}),
            missing=MissingValueQuality.model_validate(row.missing or {}),
            saturation=SaturationQuality.model_validate(row.saturation or {}),
            stationarity=StationarityQuality.model_validate(row.stationarity or {}),
            speed_variation=SpeedVariationQuality.model_validate(row.speed_variation or {}),
            tachometer=TachometerQuality.model_validate(row.tachometer or {}),
            recommended_analysis_domain=row.recommended_analysis_domain or [],
            global_warnings=row.global_warnings or [],
            contraindications=row.contraindications or [],
        )
