"""Skill 注册表。

核心机制：所有诊断工具都要走 ``SkillRegistry`` 注册 + 查询，**不能**绕过
直接调用。这样：

* 工具列表（``list_action_cards``）能驱动 UI / agent 做选择；
* 同名 skill 注册会被 ``register`` 覆盖最新一次（阶段 1 不强制报错，避免阶段 2+
  动态替换 skill 时麻烦）。
"""
from __future__ import annotations

from skills.base_skill import BaseSkill


class SkillRegistry:
    """``skill_name -> BaseSkill`` 的进程级单例（``app/dependencies.get_skill_registry``）。"""

    def __init__(self) -> None:
        self._skills: dict[str, BaseSkill] = {}

    def register(self, skill: BaseSkill) -> None:
        """注册单个 skill。键来自 ``skill.action_card.name``。"""
        self._skills[skill.action_card.name] = skill

    def get(self, skill_name: str) -> BaseSkill | None:
        """根据名字取 skill；未注册返回 ``None``，由调用方决定是 raise 还是 skip。"""
        return self._skills.get(skill_name)

    def list_action_cards(self) -> list[dict[str, object]]:
        """返回全部 action card 的 JSON dict —— UI / planner agent 用它选 skill。"""
        return [skill.action_card.model_dump() for skill in self._skills.values()]
