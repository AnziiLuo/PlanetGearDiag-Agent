from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field
from schemas._enums import ReportLanguage


class AgentRunCreateRequest(BaseModel):
    session_id: str
    run_mode: str = "agentic_poc"
    provider: str = "mock"
    allow_human_gate: bool = False
    max_steps: int = 40
    goal_override: str | None = None
    disabled_modules: list[str] = Field(default_factory=list)


class AgentRunRecord(BaseModel):
    agent_run_id: str
    session_id: str
    status: str
    run_mode: str
    provider: str
    allow_human_gate: bool
    max_steps: int
    current_step_index: int
    goal: str
    report_language: ReportLanguage = "zh"
    last_error: str | None = None
    disabled_modules: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AgentMessageRecord(BaseModel):
    agent_message_id: str
    agent_run_id: str
    step_index: int
    role: str
    message_type: str
    content: str
    created_at: datetime | None = None


class AgentRunCreateResponse(BaseModel):
    agent_run: AgentRunRecord
