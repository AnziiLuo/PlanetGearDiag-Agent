"""Blackboard 初始化助手。

阶段 1 的 Blackboard 不是分布式协调机制，而是一个**会话级状态对象**：
所有 ToolCall / Evidence / Hypothesis 的 ID 集中挂在这里，让后续 agent 在做下一步
决策时只读 Blackboard 即可，无需散落地查多个仓储。

``build_initial_blackboard`` 是这条状态对象的唯一构造入口；
``BlackboardStateManager`` 后续负责按事件类型 append。
"""
from __future__ import annotations

from schemas.blackboard_schema import BlackboardState


def build_initial_blackboard(
    session_id: str,
    asset_id: str,
    signal_ids: list[str],
    user_goal: str,
) -> BlackboardState:
    """阶段 1 创建一个最小化的 BlackboardState。

    ``open_questions`` 在阶段 1 只放一条"基础诊断条件"问题；阶段 5+ 会由
    PlannerAgent 动态生成。其他字段全部为空数组，由 ``BlackboardStateManager``
    在工具调用 / 假设更新时增量追加，避免初始化时的"空状态"和后续状态混淆。
    """
    return BlackboardState(
        session_id=session_id,
        asset_id=asset_id,
        signal_ids=signal_ids,
        open_questions=[f"当前数据和元数据是否满足基础诊断条件？ user_goal={user_goal}"],
        tool_call_ids=[],
        evidence_ids=[],
        hypothesis_ids=[],
        ranked_hypothesis_ids=[],
        contradiction_ids=[],
        alternative_explanations=[],
        hypothesis_summary={},
    )
