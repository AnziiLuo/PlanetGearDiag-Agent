from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import AuditLogModel


class AuditRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, event_type: str, payload: dict, session_id: str | None = None) -> None:
        row = AuditLogModel(event_type=event_type, payload=payload, session_id=session_id)
        self.db.add(row)
        self.db.commit()

    def list_by_session(self, session_id: str) -> list[dict[str, object]]:
        rows = self.db.scalars(select(AuditLogModel).where(AuditLogModel.session_id == session_id)).all()
        return [
            {
                "event_type": r.event_type,
                "session_id": r.session_id,
                "payload": r.payload,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
