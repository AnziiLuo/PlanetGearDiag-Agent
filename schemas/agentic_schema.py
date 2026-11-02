"""PoC ReAct controller (agents/agentic_controller.py) 的 API 层 schema.

故意与 schemas/agent_schema.py (13 步 pipeline 的 schema) 分开:
- PoC 不接 human_gate / disabled_modules / step 端点, 那些字段对它无意义.
- AgentRunRecord (schemas/agent_schema.py:23) 仍复用作 get_run 返回, 因为
  ``agent_runs`` 表是共享物理表 (run_mode 字段区分模式).

仅本路由模块 (app/api/routes_agentic_runs.py) 和 runtime 包装层
(agents/agentic_runtime.py) 引用这些类型. 13 步 pipeline 不感知本文件存在.
"""
from __future__ import annotations

import os
from typing import Any

from pydantic import BaseModel, Field
from schemas._enums import ReportLanguage


def _default_agentic_provider() -> str:
    provider = os.getenv("AGENTIC_DEFAULT_PROVIDER", "mock").strip().lower()
    if provider == "acpx":
        return "claude"
    return provider if provider in {"codex", "claude", "anthropic", "openai", "deepseek", "local", "mock"} else "mock"


class AgenticRunCreateRequest(BaseModel):
    """创建 PoC run 的请求体. provider/max_steps 默认值与
    ``scripts/run_agentic_poc_v2.py`` 实测保持一致.
    """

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
