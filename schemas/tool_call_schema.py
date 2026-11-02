from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ToolCallRecord(BaseModel):
    tool_call_id: str
    session_id: str
    skill_name: str
    diagnostic_question: str = Field(min_length=1)
    parameters: dict[str, object] = Field(default_factory=dict)
    status: Literal["running", "success", "failed"]
    output: dict[str, object] = Field(default_factory=dict)
    error_message: str | None = None
    created_at: datetime
    finished_at: datetime | None = None
