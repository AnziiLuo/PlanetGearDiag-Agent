from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import AgentMessageModel
from schemas.agent_schema import AgentMessageRecord


class AgentMessageRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, item: AgentMessageRecord) -> AgentMessageRecord:
        row = AgentMessageModel(
            agent_message_id=item.agent_message_id,
            agent_run_id=item.agent_run_id,
            step_index=item.step_index,
            role=item.role,
            message_type=item.message_type,
            content=item.content,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def list_by_run(self, agent_run_id: str) -> list[AgentMessageRecord]:
        rows = self.db.scalars(
            select(AgentMessageModel).where(AgentMessageModel.agent_run_id == agent_run_id).order_by(AgentMessageModel.created_at)
        ).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: AgentMessageModel) -> AgentMessageRecord:
        return AgentMessageRecord(
            agent_message_id=row.agent_message_id,
            agent_run_id=row.agent_run_id,
            step_index=row.step_index,
            role=row.role,
            message_type=row.message_type,
            content=row.content,
            created_at=row.created_at,
        )
