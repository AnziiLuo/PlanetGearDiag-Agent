from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import TachometerRecordModel
from schemas.tachometer_schema import TachometerRecord


class TachometerRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert(self, item: TachometerRecord) -> TachometerRecord:
        row = self.db.get(TachometerRecordModel, item.tachometer_id)
        payload = {
            "signal_id": item.signal_id,
            "file_uri": item.file_uri,
            "sampling_rate_hz": item.sampling_rate_hz,
            "rpm_series": item.rpm_series,
            "time_series_sec": item.time_series_sec,
        }
        if row is None:
            row = TachometerRecordModel(tachometer_id=item.tachometer_id, **payload)
            self.db.add(row)
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def get_by_signal(self, signal_id: str) -> TachometerRecord | None:
        row = self.db.scalars(
            select(TachometerRecordModel).where(TachometerRecordModel.signal_id == signal_id)
        ).first()
        return self.to_schema(row) if row else None

    @staticmethod
    def to_schema(row: TachometerRecordModel) -> TachometerRecord:
        return TachometerRecord(
            tachometer_id=row.tachometer_id,
            signal_id=row.signal_id,
            file_uri=row.file_uri,
            sampling_rate_hz=row.sampling_rate_hz,
            rpm_series=row.rpm_series or [],
            time_series_sec=row.time_series_sec or [],
        )
