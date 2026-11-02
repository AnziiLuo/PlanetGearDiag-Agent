from __future__ import annotations

from sqlalchemy.orm import Session

from db.models import BlackboardModel
from schemas.blackboard_schema import BlackboardState


class BlackboardRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert(self, state: BlackboardState) -> BlackboardState:
        row = self.db.get(BlackboardModel, state.session_id)
        if row is None:
            row = BlackboardModel(session_id=state.session_id, snapshot=state.model_dump())
            self.db.add(row)
        else:
            row.snapshot = state.model_dump()
        self.db.commit()
        self.db.refresh(row)
        return BlackboardState.model_validate(row.snapshot)

    def get(self, session_id: str) -> BlackboardState | None:
        row = self.db.get(BlackboardModel, session_id)
        return BlackboardState.model_validate(row.snapshot) if row else None
