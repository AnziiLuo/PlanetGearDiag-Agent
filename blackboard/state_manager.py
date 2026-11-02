"""Blackboard 状态的事件级更新器。

``BlackboardRepository`` 负责真正的持久化（``BlackboardSnapshotModel``），但调用方
不应直接 ``upsert`` —— 那会跳过事件的语义。本类把每种状态变更收敛成一个语义化方法：

* ``initialize`` → 会话刚创建；
* ``append_tool_and_evidence`` → 一次工具调用结束；
* ``update_context_reference`` → 阶段 2 计算理论参照后；
* ``update_quality_state`` → 阶段 2 跑完数据质量；
* ``update_hypothesis_state`` → 阶段 4 假设排序变化；
* ``update_agent_runtime_state`` → 阶段 5 agent 当前 step / 决策。

这样 trace 接口可以从最近 snapshot 重建语义事件序列。
"""
from __future__ import annotations

from db.repositories.blackboard_repository import BlackboardRepository
from schemas.blackboard_schema import BlackboardState


class BlackboardStateManager:
    def __init__(self, repo: BlackboardRepository):
        self.repo = repo

    def initialize(self, state: BlackboardState) -> BlackboardState:
        return self.repo.upsert(state)

    def append_tool_and_evidence(
        self,
        session_id: str,
        tool_call_id: str,
        evidence_ids: list[str],
    ) -> BlackboardState:
        current = self.repo.get(session_id)
        if current is None:
            raise ValueError(f"blackboard not found: {session_id}")
        updated = current.model_copy(deep=True)
        updated.tool_call_ids.append(tool_call_id)
        updated.evidence_ids.extend(evidence_ids)
        return self.repo.upsert(updated)

    def update_context_reference(
        self,
        session_id: str,
        reference_id: str,
        summary: dict[str, object],
        warnings: list[str],
        contraindications: list[str],
    ) -> BlackboardState:
        current = self.repo.get(session_id)
        if current is None:
            raise ValueError(f"blackboard not found: {session_id}")
        updated = current.model_copy(deep=True)
        updated.theoretical_reference_id = reference_id
        updated.theoretical_reference_summary = summary
        updated.warnings.extend(warnings)
        updated.contraindications.extend(contraindications)
        return self.repo.upsert(updated)

    def update_reference_refinement(
        self,
        session_id: str,
        refined_speed_scale: float,
        source: str,
    ) -> BlackboardState:
        """B3 (PoC改进建议): speed_refiner 的 δ 写回 theoretical_reference_summary。

        后续 ParameterAgent 平铺 ``refined_speed_scale`` 进 skill 参数, 所有参照
        生成 (build_frequency_references) 以该 scale 为初值。
        """
        current = self.repo.get(session_id)
        if current is None:
            raise ValueError(f"blackboard not found: {session_id}")
        updated = current.model_copy(deep=True)
        summary = dict(updated.theoretical_reference_summary or {})
        summary["refined_speed_scale"] = float(refined_speed_scale)
        summary["refined_speed_source"] = source
        updated.theoretical_reference_summary = summary
        return self.repo.upsert(updated)

    def update_quality_state(
        self,
        session_id: str,
        quality_report_id: str,
        segment_ids: list[str],
        quality_state: dict[str, object],
        warnings: list[str],
        contraindications: list[str],
    ) -> BlackboardState:
        current = self.repo.get(session_id)
        if current is None:
            raise ValueError(f"blackboard not found: {session_id}")
        updated = current.model_copy(deep=True)
        updated.quality_report_ids.append(quality_report_id)
        updated.usable_segment_ids.extend(segment_ids)
        updated.quality_state = quality_state
        updated.warnings.extend(warnings)
        updated.contraindications.extend(contraindications)
        return self.repo.upsert(updated)

    def update_hypothesis_state(
        self,
        session_id: str,
        hypothesis_ids: list[str],
        ranked_hypothesis_ids: list[str],
        contradiction_ids: list[str],
        alternative_explanations: list[str],
        hypothesis_summary: dict[str, object],
    ) -> BlackboardState:
        current = self.repo.get(session_id)
        if current is None:
            raise ValueError(f"blackboard not found: {session_id}")
        updated = current.model_copy(deep=True)
        updated.hypothesis_ids = list(dict.fromkeys(hypothesis_ids))
        updated.ranked_hypothesis_ids = list(dict.fromkeys(ranked_hypothesis_ids))
        updated.contradiction_ids = list(dict.fromkeys(contradiction_ids))
        updated.alternative_explanations = list(dict.fromkeys(alternative_explanations))
        updated.hypothesis_summary = hypothesis_summary
        return self.repo.upsert(updated)

    def update_agent_runtime_state(
        self,
        session_id: str,
        agent_run_id: str,
        agent_step_id: str,
        diagnostic_question: str,
        selected_skill: str | None,
        stop_decision: str | None,
    ) -> BlackboardState:
        current = self.repo.get(session_id)
        if current is None:
            raise ValueError(f"blackboard not found: {session_id}")
        updated = current.model_copy(deep=True)
        updated.active_agent_run_id = agent_run_id
        updated.latest_agent_step_id = agent_step_id
        updated.latest_diagnostic_question = diagnostic_question
        updated.latest_selected_skill = selected_skill
        updated.latest_stop_decision = stop_decision
        return self.repo.upsert(updated)
