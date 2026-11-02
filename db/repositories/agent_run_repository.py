from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import AgentRunModel
from schemas.agent_schema import AgentRunRecord


class AgentRunRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, item: AgentRunRecord) -> AgentRunRecord:
        row = AgentRunModel(
            agent_run_id=item.agent_run_id,
            session_id=item.session_id,
            status=item.status,
            run_mode=item.run_mode,
            provider=item.provider,
            allow_human_gate=item.allow_human_gate,
            max_steps=item.max_steps,
            current_step_index=item.current_step_index,
            goal=item.goal,
            report_language=item.report_language,
            last_error=item.last_error,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def update(self, item: AgentRunRecord) -> AgentRunRecord:
        row = self.db.get(AgentRunModel, item.agent_run_id)
        if row is None:
            raise KeyError(item.agent_run_id)
        row.status = item.status
        row.run_mode = item.run_mode
        row.provider = item.provider
        row.allow_human_gate = item.allow_human_gate
        row.max_steps = item.max_steps
        row.current_step_index = item.current_step_index
        row.goal = item.goal
        row.last_error = item.last_error
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def get(self, agent_run_id: str) -> AgentRunRecord | None:
        row = self.db.get(AgentRunModel, agent_run_id)
        return self.to_schema(row) if row else None

    def list_by_session(self, session_id: str) -> list[AgentRunRecord]:
        rows = self.db.scalars(select(AgentRunModel).where(AgentRunModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: AgentRunModel) -> AgentRunRecord:
        return AgentRunRecord(
            agent_run_id=row.agent_run_id,
            session_id=row.session_id,
            status=row.status,
            run_mode=row.run_mode,
            provider=row.provider,
            allow_human_gate=row.allow_human_gate,
            max_steps=row.max_steps,
            current_step_index=row.current_step_index,
            goal=row.goal,
            report_language=row.report_language,
            last_error=row.last_error,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
