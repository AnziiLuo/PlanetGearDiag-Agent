"""阶段 1 / 2：EvidenceObject schema。

阶段 2 的几乎每个 skill 都会输出至少一条 EvidenceObject。本 schema 强制要求：

- ``does_not_prove`` 必须显式列出"该 evidence 不能推出的结论"，
  阻止 ReportAgent 把"采样合规"误读成"齿轮无故障"；
- ``limitations`` / ``assumptions`` 与 ``does_not_prove`` 并列：
  分别表达"此次推导的局限"与"为得出此结论而做的物理假设"；
- ``recommended_next_questions`` 让后续 PlannerAgent 能基于上一次 evidence 决定下一步。

阶段 5+ 的诊断 skill 会进一步扩展 ``supports`` / ``refutes`` 的强度配置。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class EvidenceSupport(BaseModel):
    """对单个假设的支持/反对强度。``support_strength`` 限定在 [0, 1]。"""

    hypothesis: str
    support_strength: float = Field(ge=0.0, le=1.0)


class EvidenceObject(BaseModel):
    """阶段 2+ 全部 skill 的统一证据载体。

    每条 evidence 都被持久化到 ``evidence_objects`` 表；BlackboardState 以
    ``evidence_ids`` 列表引用它们。Trace 接口和 LAUI 仪表盘按 evidence_type 过滤显示。
    """

    evidence_id: str
    session_id: str
    evidence_type: str
    method: str
    confidence_hint: float = Field(ge=0.0, le=1.0)
    observed: dict[str, object] = Field(default_factory=dict)
    supports: list[EvidenceSupport] = Field(default_factory=list)
    refutes: list[EvidenceSupport] = Field(default_factory=list)
    does_not_prove: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    recommended_next_questions: list[str] = Field(default_factory=list)
