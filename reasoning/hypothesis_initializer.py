"""阶段四：HypothesisInitializer。

把"为某个 session 初始化候选假设"的逻辑封装为可独立调用的函数。
当前 HypothesisAgent.initialize_session 已经实现了这一动作,本模块作为
更细粒度的复用入口存在,便于测试与未来 LLM-driven 初始化逻辑替换。
"""
from __future__ import annotations

from typing import Iterable

from core.ids import new_hypothesis_id
from reasoning.hypothesis_catalog import HypothesisDefinition, normalized_catalog
from schemas.hypothesis_schema import HypothesisState


def build_initial_states(
    session_id: str,
    *,
    catalog: Iterable[HypothesisDefinition] | None = None,
) -> list[HypothesisState]:
    """根据 hypothesis_catalog 为某 session 创建初始 HypothesisState 列表。

    参数说明:
    - ``session_id``: 必填,关联的诊断会话 ID。
    - ``catalog``  : 可选;不传则用 ``normalized_catalog()``。

    输出:
    - ``list[HypothesisState]``,confidence_level 默认为 ``low``,
      score_breakdown 仅含 prior。
    """
    catalog_iter = list(catalog) if catalog is not None else normalized_catalog()
    states: list[HypothesisState] = []
    for definition in catalog_iter:
        states.append(
            HypothesisState(
                hypothesis_id=new_hypothesis_id(),
                session_id=session_id,
                name=definition.name,
                description=definition.description,
                prior=definition.prior,
                current_score=definition.prior,
                confidence_level="low",
                missing_evidence=list(definition.default_missing_evidence),
                alternative_explanations=list(definition.default_alternatives),
                assumptions=list(definition.assumptions),
                next_best_questions=[],
                score_breakdown={
                    "prior": definition.prior,
                    "support_sum": 0.0,
                    "contradiction_penalty": 0.0,
                    "missing_penalty": 0.0,
                    "consistency_bonus": 0.0,
                },
            )
        )
    return states
