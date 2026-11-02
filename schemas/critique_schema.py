"""阶段四：反证 / 替代解释 schema。

CriticAgent 的输出统一通过本 schema 表达:
- ``ContradictionItem``      : 单条反证(规则名、严重等级、影响目标)
- ``AlternativeCause``       : 替代解释(plausibility + 建议检查动作)
- ``CritiqueRecord``         : 单次 critique 调用的聚合记录
- ``OverclaimWarning``       : 过度解释告警(纯字符串,简化形式)

设计要点
--------
1. 严重等级使用 ``CritiqueSeverity`` Literal,low / medium / high 三档。
2. ``CritiqueRecord.target`` 表示这次 critique 是针对整个 board、单个 hypothesis、
   单条 evidence,还是 planned conclusion 做的。
3. ``ContradictionItem`` 是 API/UI 层的聚合容器(可以引用多假设/多证据);
   ``ContradictionRecord`` (在 ``schemas/hypothesis_schema.py``) 是 1:1 的
   持久化记录。两者通过本文件的 ``contradiction_record_to_item`` /
   ``contradiction_item_to_records`` 适配器双向互转,持久化时永远走 Record,
   API 出口走 Item。
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from schemas._enums import CritiqueSeverity
from schemas.hypothesis_schema import ContradictionRecord


class ContradictionItem(BaseModel):
    """单条反证记录。``rule_name`` 与 ``configs/contradiction_rules.yaml`` 中的键对应。"""

    contradiction_id: str
    rule_name: str
    severity: CritiqueSeverity
    message: str
    affected_hypotheses: list[str] = Field(default_factory=list)
    affected_evidence_ids: list[str] = Field(default_factory=list)
    recommended_action: str | None = None


class AlternativeCause(BaseModel):
    """替代解释。``plausibility`` 取 [0, 1],与 hypothesis_score 同区间。"""

    cause_name: str
    category: Literal[
        "measurement_issue",
        "operating_condition",
        "context_effect",
        "other_component_fault",
        "unknown",
    ]
    plausibility: float = Field(ge=0.0, le=1.0)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    reason: str
    suggested_checks: list[str] = Field(default_factory=list)


class CritiqueRecord(BaseModel):
    """一次 critique 调用的完整记录。"""

    critique_id: str
    session_id: str
    target: Literal[
        "hypothesis_board",
        "hypothesis",
        "evidence",
        "planned_conclusion",
    ]
    target_id: str | None = None

    contradictions: list[ContradictionItem] = Field(default_factory=list)
    alternative_causes: list[AlternativeCause] = Field(default_factory=list)
    overclaim_warnings: list[str] = Field(default_factory=list)
    missing_context_warnings: list[str] = Field(default_factory=list)

    summary: str = ""
    created_at: datetime | None = None


def contradiction_record_to_item(record: ContradictionRecord) -> ContradictionItem:
    """把数据库持久化的 ContradictionRecord 适配为 API 层的 ContradictionItem。"""
    return ContradictionItem(
        contradiction_id=record.contradiction_id,
        rule_name=record.rule_name,
        severity=record.severity,  # type: ignore[arg-type]
        message=record.message,
        affected_hypotheses=[record.hypothesis_id] if record.hypothesis_id else [],
        affected_evidence_ids=[record.evidence_id] if record.evidence_id else [],
        recommended_action=None,
    )


def contradiction_item_to_records(
    item: ContradictionItem,
    *,
    session_id: str,
) -> list[ContradictionRecord]:
    """把 API 层的聚合 ContradictionItem 拆回 1:N 的 ContradictionRecord 列表。

    每对 (hypothesis_id, evidence_id) 生成一条 record;若 affected 列表为空,
    生成一条 hypothesis_id/evidence_id 为空字符串的 record。
    """
    hypotheses = item.affected_hypotheses or [""]
    evidences = item.affected_evidence_ids or [""]
    records: list[ContradictionRecord] = []
    for hypothesis_id in hypotheses:
        for evidence_id in evidences:
            records.append(
                ContradictionRecord(
                    contradiction_id=item.contradiction_id,
                    session_id=session_id,
                    hypothesis_id=hypothesis_id,
                    evidence_id=evidence_id,
                    rule_name=item.rule_name,
                    severity=item.severity,
                    message=item.message,
                )
            )
    return records
