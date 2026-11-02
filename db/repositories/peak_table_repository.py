from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import PeakTableModel
from schemas.peak_schema import PeakItem, PeakTable


class PeakTableRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert(self, item: PeakTable) -> PeakTable:
        row = self.db.get(PeakTableModel, item.peak_table_id)
        payload = {
            "session_id": item.session_id,
            "signal_id": item.signal_id,
            "analysis_result_id": item.analysis_result_id,
            "x_unit": item.x_unit,
            "peaks": [peak.model_dump() for peak in item.peaks],
        }
        if row is None:
            row = PeakTableModel(peak_table_id=item.peak_table_id, **payload)
            self.db.add(row)
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def get(self, peak_table_id: str) -> PeakTable | None:
        row = self.db.get(PeakTableModel, peak_table_id)
        return self.to_schema(row) if row else None

    def list_by_session(self, session_id: str) -> list[PeakTable]:
        rows = self.db.scalars(select(PeakTableModel).where(PeakTableModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: PeakTableModel) -> PeakTable:
        return PeakTable(
            peak_table_id=row.peak_table_id,
            session_id=row.session_id,
            signal_id=row.signal_id,
            analysis_result_id=row.analysis_result_id,
            x_unit=row.x_unit,
            peaks=[PeakItem.model_validate(peak) for peak in (row.peaks or [])],
        )
