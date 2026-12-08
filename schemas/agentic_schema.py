"""Request and response schemas for diagnostic controller runs."""
from __future__ import annotations

import os
from typing import Any

from pydantic import BaseModel, Field
from schemas._enums import ReportLanguage


def _default_agentic_provider() -> str:
    provider = os.getenv("AGENTIC_DEFAULT_PROVIDER", "mock").strip().lower()
    return provider if provider in {"codex", "claude", "anthropic", "openai", "deepseek", "local", "mock"} else "mock"


class AgenticRunCreateRequest(BaseModel):
    """Create a diagnostic run with a fixed output language and step budget."""

    session_id: str
    report_language: ReportLanguage = "zh"
    provider: str = Field(default_factory=_default_agentic_provider)
    max_steps: int = 40
    goal_override: str | None = None


class AgenticRunSummary(BaseModel):
    """controller._summary() (agentic_controller.py:1644) 的 API 视图.

    后端从 ``agent_messages`` 表反向重组, 与 controller in-memory 返回一致.
    """

    session_id: str
    agent_run_id: str
    status: str
    steps_used: int
    max_steps: int
    skills_called: list[str] = Field(default_factory=list)
    rag_questions: list[str] = Field(default_factory=list)
    hypothesis_updates: list[dict[str, Any]] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    finalized: dict[str, Any] | None = None


class AgenticMessagesResponse(BaseModel):
    """``GET /api/agentic-runs/{id}/messages`` 的统一响应壳."""

    messages: list[dict[str, Any]] = Field(default_factory=list)
