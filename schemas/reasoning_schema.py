"""阶段四：推理状态更新 schema。

把"更新一次 reasoning state"的输入/输出抽成两个 Pydantic 模型,作为
``/api/reasoning/{session_id}/update`` 与 Orchestrator.update_reasoning_state
之间的统一契约。

输入:
- ``session_id``               : 必填,会话 ID
- ``include_evidence_ids``     : 可选,只更新指定 evidence(增量更新)
- ``force_recompute``          : 可选,是否强制重算 evidence_graph

输出:
- ``evidence_graph_id``        : 更新后的图快照(若实现了 snapshot)
- ``updated_hypothesis_ids``   : 本次被更新的假设
- ``critique_id``              : 关联的 CritiqueRecord(若有)
- ``next_question_ids``        : 生成的下一步问题
- ``summary``                  : 顶级摘要(top_hypothesis / main_warning / next_focus)
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ReasoningUpdateRequest(BaseModel):
    """推理状态更新请求。"""

    session_id: str
    include_evidence_ids: list[str] | None = None
    force_recompute: bool = False


class ReasoningUpdateResult(BaseModel):
    """推理状态更新结果。"""

    session_id: str
    evidence_graph_id: str | None = None
    updated_hypothesis_ids: list[str] = Field(default_factory=list)
    critique_id: str | None = None
    next_question_ids: list[str] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)


class ReasoningSummary(BaseModel):
    """ReasoningStateAgent 的 compact state 输出,用于供 Planner 使用。"""

    session_id: str
    top_hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    main_contradictions: list[str] = Field(default_factory=list)
    recommended_focus: list[str] = Field(default_factory=list)
    blackboard_excerpt: dict[str, Any] = Field(default_factory=dict)
