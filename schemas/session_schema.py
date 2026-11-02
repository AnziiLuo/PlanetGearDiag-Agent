from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from schemas._enums import SessionStatus


class DiagnosticSessionCreateRequest(BaseModel):
    asset_id: str
    signal_ids: list[str] = Field(min_length=1)
    user_goal: str = Field(min_length=1)


class DiagnosticSessionResponse(BaseModel):
    session_id: str
    asset_id: str
    signal_ids: list[str]
    user_goal: str
    status: SessionStatus
    blackboard_initialized: bool
    created_at: datetime
