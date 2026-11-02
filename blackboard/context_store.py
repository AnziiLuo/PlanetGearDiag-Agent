"""阶段 2 引入的 *上下文读视图* helper（Context Store）。

为什么要单独再加一层 helper：

* ``BlackboardStateManager`` 关注 **写**（事件级 update）；
* ``BlackboardRepository`` 关注 **持久化**（snapshot 读写）；
* 但是阶段 2 之后会有大量后续诊断 skill / agent 需要从 Blackboard 中读取
  *物理参照系* 与 *数据质量* 等聚合视图。如果每个调用方都去手动拼这两份字段，
  会出现：

    1. 有的 skill 只读 ``theoretical_reference_id`` 而忽略 ``warnings``；
    2. 有的 skill 把 ``contraindications`` 与 ``warnings`` 混用；
    3. ``quality_state`` 字典格式被各处不一致地解构。

  所以阶段 2 集中提供这一层只读访问器：每个 getter 返回 *标准化* 的字典（缺失
  时返回空结构而非 ``None``），调用方按统一约定读取即可。

设计约束：
- **绝不写状态**。任何写操作必须走 ``BlackboardStateManager``。
- 不抛 KeyError。Blackboard 在阶段 2 初始化前可能尚无理论参照 / 质量报告，
  这种 *上下文未就绪* 是合法状态，调用方需要显式检查。
- 输出结构稳定，避免在阶段 5+ 重命名后破坏下游 skill。
"""
from __future__ import annotations

from typing import Any

from db.repositories.blackboard_repository import BlackboardRepository
from schemas.blackboard_schema import BlackboardState


class ContextStore:
    """对 Blackboard 的只读视图，专供阶段 2+ 的 ToolSelector / 诊断 skill 使用。"""

    def __init__(self, repo: BlackboardRepository):
        self.repo = repo

    # ---- 基础获取 ----------------------------------------------------------
    def get_state(self, session_id: str) -> BlackboardState | None:
        """返回完整 BlackboardState；不存在时返回 ``None``。"""
        return self.repo.get(session_id)

    # ---- 物理参照系视图 ----------------------------------------------------
    def get_theoretical_reference_summary(self, session_id: str) -> dict[str, Any]:
        """返回 ``theoretical_reference_summary``。

        没有理论参照时返回空 dict（而不是 ``None``），方便调用方用
        ``summary.get("mesh_frequency_hz")`` 这种宽松取值方式。
        """
        state = self.repo.get(session_id)
        if state is None:
            return {}
        return dict(state.theoretical_reference_summary or {})

    def get_theoretical_reference_id(self, session_id: str) -> str | None:
        """返回最新引用的 ``reference_id``，未构建时返回 ``None``。"""
        state = self.repo.get(session_id)
        if state is None:
            return None
        return state.theoretical_reference_id

    # ---- 数据质量视图 ------------------------------------------------------
    def get_quality_state(self, session_id: str) -> dict[str, Any]:
        """返回 ``quality_state`` 字典；未跑过 quality 时返回空 dict。"""
        state = self.repo.get(session_id)
        if state is None:
            return {}
        return dict(state.quality_state or {})

    def get_quality_report_ids(self, session_id: str) -> list[str]:
        """返回 ``quality_report_ids`` 列表的拷贝；未运行时返回空列表。"""
        state = self.repo.get(session_id)
        if state is None:
            return []
        return list(state.quality_report_ids or [])

    def get_usable_segment_ids(self, session_id: str) -> list[str]:
        """返回 ``usable_segment_ids``；用于后续 skill 选定可用分段。"""
        state = self.repo.get(session_id)
        if state is None:
            return []
        return list(state.usable_segment_ids or [])

    def get_recommended_analysis_domains(self, session_id: str) -> list[str]:
        """从 ``quality_state.recommended_analysis_domain`` 中提取建议分析域。

        阶段 2 的 ``QualityAgent`` 会把这些域写进 ``quality_state``。
        ToolSelector 读取后用于在 ``frequency_domain`` / ``order_domain`` 等
        分支之间挑选；空列表表示尚未跑过质量检查。
        """
        quality_state = self.get_quality_state(session_id)
        domains = quality_state.get("recommended_analysis_domain", [])
        if not isinstance(domains, list):
            return []
        return [str(domain) for domain in domains]

    # ---- 阻断 / 警示视图 ---------------------------------------------------
    def get_warnings(self, session_id: str) -> list[str]:
        """阶段 2 累积的所有 warning 文本。"""
        state = self.repo.get(session_id)
        if state is None:
            return []
        return list(state.warnings or [])

    def get_contraindications(self, session_id: str) -> list[str]:
        """所有禁忌条目；ToolSelector 应据此屏蔽不适用的 skill。"""
        state = self.repo.get(session_id)
        if state is None:
            return []
        return list(state.contraindications or [])

    def has_contraindication(self, session_id: str, key: str) -> bool:
        """便利方法：判断特定 contraindication 是否存在。"""
        return key in self.get_contraindications(session_id)

    # ---- 状态就绪检查 ------------------------------------------------------
    def is_context_ready(self, session_id: str) -> bool:
        """是否已经构建了 TheoreticalReference。"""
        return self.get_theoretical_reference_id(session_id) is not None

    def is_quality_ready(self, session_id: str) -> bool:
        """是否已经至少跑过一次基础数据质量检查。"""
        return len(self.get_quality_report_ids(session_id)) > 0

    def stage2_ready(self, session_id: str) -> bool:
        """阶段 2 整体就绪：理论参照与质量报告都已写入。

        后续阶段（5+）的 PlannerAgent 在选择诊断 skill 之前应先调用此方法，
        否则应触发 ContextAgent / QualityAgent 完成初始化。
        """
        return self.is_context_ready(session_id) and self.is_quality_ready(session_id)
