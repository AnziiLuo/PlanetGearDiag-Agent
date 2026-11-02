from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import TheoreticalReferenceModel
from schemas.theoretical_reference_schema import (
    MemberSpeed,
    MeshFrequencyReference,
    OrderReferenceItem,
    SidebandCandidate,
    SpeedReference,
    TheoreticalReference,
)


class TheoreticalReferenceRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert(self, item: TheoreticalReference) -> TheoreticalReference:
        row = self.db.get(TheoreticalReferenceModel, item.reference_id)
        payload = {
            "session_id": item.session_id,
            "signal_id": item.signal_id,
            "reliability": item.reliability,
            "member_speeds": [x.model_dump() for x in item.member_speeds],
            "mesh_frequency": item.mesh_frequency.model_dump(),
            "sideband_candidates": [x.model_dump() for x in item.sideband_candidates],
            "order_references": [x.model_dump() for x in item.order_references],
            "speed_reference": item.speed_reference.model_dump(mode="json") if item.speed_reference else {},
            "assumptions": item.assumptions,
            "warnings": item.warnings,
        }
        if row is None:
            row = TheoreticalReferenceModel(reference_id=item.reference_id, **payload)
            self.db.add(row)
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def get_by_session(self, session_id: str) -> TheoreticalReference | None:
        row = self.db.scalars(
            select(TheoreticalReferenceModel).where(TheoreticalReferenceModel.session_id == session_id)
        ).first()
        return self.to_schema(row) if row else None

    @staticmethod
    def to_schema(row: TheoreticalReferenceModel) -> TheoreticalReference:
        return TheoreticalReference(
            reference_id=row.reference_id,
            session_id=row.session_id,
            signal_id=row.signal_id,
            reliability=row.reliability,
            member_speeds=[MemberSpeed.model_validate(x) for x in (row.member_speeds or [])],
            mesh_frequency=MeshFrequencyReference.model_validate(row.mesh_frequency or {}),
            sideband_candidates=[SidebandCandidate.model_validate(x) for x in (row.sideband_candidates or [])],
            order_references=[OrderReferenceItem.model_validate(x) for x in (row.order_references or [])],
            speed_reference=SpeedReference.model_validate(row.speed_reference or {}),
            assumptions=row.assumptions or [],
            warnings=row.warnings or [],
        )
