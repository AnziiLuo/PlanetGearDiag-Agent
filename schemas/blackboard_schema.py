"""阶段 1 / 2：BlackboardState schema。

Blackboard 是会话级别的"中央状态"：
- 阶段 1 持久化 session/signals/tool_calls/evidence_ids；
- 阶段 2 在此基础上追加 *物理参照系* 与 *数据质量* 视图；
- 阶段 4+ 追加 hypothesis / contradiction；
- 阶段 5+ 追加 agent_runtime 状态（agent_run_id / step_id / 选中 skill 等）。

阶段 2 关键新增字段：

- ``theoretical_reference_id`` + ``theoretical_reference_summary``：物理参照系；
- ``quality_report_ids`` + ``quality_state``：数据质量层；
- ``usable_segment_ids``：``segment_quality_ranker`` 推荐的可用分段；
- ``contraindications`` / ``warnings``：阶段 2 累积的禁忌 / 警示。

后续 PlannerAgent / ToolSelectionAgent 通过 ``blackboard/context_store.ContextStore``
只读访问这些字段，不会再直接 ``model_copy`` 修改 BlackboardState。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class BlackboardState(BaseModel):
    """会话级中央状态对象。所有阶段共用，按字段语义分组持久化到 ``blackboard_snapshots``。"""

    session_id: str
    asset_id: str
    signal_ids: list[str] = Field(default_factory=list)

    # ---- 阶段 1：通用诊断元数据 ------------------------------------------------
    open_questions: list[str] = Field(default_factory=list)
    tool_call_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)

    # ---- 阶段 2：物理参照系 ---------------------------------------------------
    theoretical_reference_id: str | None = None
    theoretical_reference_summary: dict[str, object] = Field(default_factory=dict)

    # ---- 阶段 2：数据质量层 ---------------------------------------------------
    quality_report_ids: list[str] = Field(default_factory=list)
    quality_state: dict[str, object] = Field(default_factory=dict)
    usable_segment_ids: list[str] = Field(default_factory=list)

    # ---- 阶段 2：禁忌 / 警示 ---------------------------------------------------
    contraindications: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    # ---- 阶段 4+：假设排序状态 -------------------------------------------------
    hypothesis_ids: list[str] = Field(default_factory=list)
    ranked_hypothesis_ids: list[str] = Field(default_factory=list)
    contradiction_ids: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    hypothesis_summary: dict[str, object] = Field(default_factory=dict)

    # ---- 阶段 5+：AgentRuntime 状态 -------------------------------------------
    active_agent_run_id: str | None = None
    latest_agent_step_id: str | None = None
    latest_diagnostic_question: str | None = None
    latest_selected_skill: str | None = None
    latest_stop_decision: str | None = None
