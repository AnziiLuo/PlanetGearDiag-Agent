"""阶段四：下一步诊断问题 schema。

NextDiagnosticQuestion 用于把 hypothesis 的缺失证据转化为可执行的下一步动作:
- ``question_text``                 : 自然语言问题(中文,面向 UI)
- ``question_type``                 : 问题分类(用于 PlannerAgent 决策)
- ``related_hypotheses``            : 这个问题对哪些假设有影响
- ``expected_information_gain``     : 期望信息增益(0-1)
- ``priority``                      : 综合优先级(0-1)
- ``suggested_skills``              : 推荐调用的 skill 列表
- ``required_preconditions``        : 该问题成立的前提(如 tachometer 可用)
- ``reason``                        : 触发该问题的解释,通常引用某条 missing_evidence
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# 下一步问题分类(扩展时同步更新 next_question_rules.yaml)
NextQuestionType = Literal[
    "data_quality",
    "context_completion",
    "frequency_verification",
    "periodicity_verification",
    "envelope_verification",
    "order_domain_verification",
    "tsa_verification",
    "multi_segment_repeatability",
    "alternative_cause_check",
    "hypothesis_discrimination",
]


class NextDiagnosticQuestion(BaseModel):
    """单个下一步诊断问题。"""

    question_id: str
    session_id: str
    question_text: str
    question_type: NextQuestionType

    related_hypotheses: list[str] = Field(default_factory=list)
    expected_information_gain: float = Field(ge=0.0, le=1.0)
    priority: float = Field(ge=0.0, le=1.0)

    suggested_skills: list[str] = Field(default_factory=list)
    required_preconditions: list[str] = Field(default_factory=list)
    reason: str = ""

    created_at: datetime | None = None
