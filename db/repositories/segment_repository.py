from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import SignalSegmentModel
from schemas.segment_schema import SignalSegment


class SegmentRepository:
    def __init__(self, db: Session):
        self.db = db

    def replace_for_signal(self, session_id: str, signal_id: str, segments: list[SignalSegment]) -> list[SignalSegment]:
        rows = self.db.scalars(
            select(SignalSegmentModel).where(
                SignalSegmentModel.session_id == session_id,
                SignalSegmentModel.signal_id == signal_id,
            )
        ).all()
        for row in rows:
            self.db.delete(row)
        self.db.flush()
        for segment in segments:
            self.db.add(
                SignalSegmentModel(
                    segment_id=segment.segment_id,
                    session_id=segment.session_id,
                    signal_id=segment.signal_id,
                    start_sec=segment.start_sec,
                    end_sec=segment.end_sec,
                    quality_score=segment.quality_score,
                    recommended_for=segment.recommended_for,
                    warnings=segment.warnings,
                )
            )
        self.db.commit()
        return self.list_by_session(session_id)

    def list_by_session(self, session_id: str) -> list[SignalSegment]:
        rows = self.db.scalars(select(SignalSegmentModel).where(SignalSegmentModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    def get(self, segment_id: str) -> SignalSegment | None:
        row = self.db.get(SignalSegmentModel, segment_id)
        return self.to_schema(row) if row else None

    def list_by_signal(self, session_id: str, signal_id: str) -> list[SignalSegment]:
        rows = self.db.scalars(
            select(SignalSegmentModel).where(
                SignalSegmentModel.session_id == session_id,
                SignalSegmentModel.signal_id == signal_id,
            )
        ).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: SignalSegmentModel) -> SignalSegment:
        return SignalSegment(
            segment_id=row.segment_id,
            session_id=row.session_id,
            signal_id=row.signal_id,
            start_sec=row.start_sec,
            end_sec=row.end_sec,
            quality_score=row.quality_score,
            recommended_for=row.recommended_for or [],
            warnings=row.warnings or [],
        )
