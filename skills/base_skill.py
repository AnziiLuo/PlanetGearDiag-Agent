"""所有 skill 的抽象基类。

契约
-----------
1. 每个 skill 必须有 ``action_card``，描述它的诊断意图、输入输出与不能证明的事项；
2. ``run`` 接收 ``SkillExecutionContext`` + ``parameters``，返回 ``SkillResult``，
   后者必须包含至少一条 ``EvidenceObject`` —— 即使是失败 / 占位也要给出明确的
   "本次调用没产生新证据"，避免后续阶段误读；
3. 不允许在 ``run`` 内部直接调 LLM；
4. 不允许在 ``run`` 内部直接读对象存储 —— 通过 repositories 拿到已登记的元数据，
   需要原始数据时再向 repository 提供的 helper 申请，便于审计。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from schemas.skill_schema import SkillActionCard
from skills.skill_result import SkillResult


@dataclass
class SkillExecutionContext:
    """跨 skill 共享的执行上下文。

    ``repositories`` 是一个松散的 dict —— 谁在 ``app/dependencies.py`` 里组装就由
    那一侧负责放入合适的 repository。这样可以避免 BaseSkill 直接依赖具体仓储，
    便于阶段 8 evaluator 用 mock repository 跑离线评测。
    """

    session_id: str
    asset_id: str
    signal_ids: list[str]
    repositories: dict[str, Any]


class BaseSkill(ABC):
    """阶段 1 的 skill 抽象基类（详见模块 docstring）。"""

    action_card: SkillActionCard

    @abstractmethod
    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        raise NotImplementedError
