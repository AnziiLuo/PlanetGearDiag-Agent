from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ToolCallModel
from schemas.tool_call_schema import ToolCallRecord


class ToolCallRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_running(
        self,
        tool_call_id: str,
        session_id: str,
        skill_name: str,
        diagnostic_question: str,
        parameters: dict[str, object],
    ) -> ToolCallRecord:
        model = ToolCallModel(
            tool_call_id=tool_call_id,
            session_id=session_id,
            skill_name=skill_name,
            diagnostic_question=diagnostic_question,
            parameters=parameters,
            status="running",
            output={},
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def mark_success(self, tool_call_id: str, output: dict[str, object]) -> ToolCallRecord:
        model = self.db.get(ToolCallModel, tool_call_id)
        if model is None:
            raise KeyError(tool_call_id)
        model.status = "success"
        model.output = output
        model.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def mark_failed(self, tool_call_id: str, error_message: str) -> ToolCallRecord:
        model = self.db.get(ToolCallModel, tool_call_id)
        if model is None:
            raise KeyError(tool_call_id)
        model.status = "failed"
        model.error_message = error_message
        model.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def list_by_session(self, session_id: str) -> list[ToolCallRecord]:
        rows = self.db.scalars(select(ToolCallModel).where(ToolCallModel.session_id == session_id)).all()
        return [self.to_schema(r) for r in rows]

    @staticmethod
    def to_schema(model: ToolCallModel) -> ToolCallRecord:
        return ToolCallRecord(
            tool_call_id=model.tool_call_id,
            session_id=model.session_id,
            skill_name=model.skill_name,
            diagnostic_question=model.diagnostic_question,
            parameters=model.parameters or {},
            status=model.status,
            output=model.output or {},
            error_message=model.error_message,
            created_at=model.created_at,
            finished_at=model.finished_at,
        )
