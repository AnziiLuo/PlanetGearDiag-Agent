"""阶段 2 skill：``TachometerQualityCheckSkill``。

诊断意图：判断 tachometer 是否可用作阶次域 / TSA 的速度参考。

阶段 2 简化策略：仅检查 record 是否存在 + rpm_series 是否含 NaN/Inf；
更细粒度的 jitter / pulse_count / 时间轴对齐检查放到阶段 3+。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from dsp.tachometer import evaluate_tachometer
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class TachometerQualityCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="tachometer_quality_check",
        description="Assess whether tachometer data is available and usable.",
        diagnostic_intents=["check_tachometer_quality"],
        evidence_targets=["tachometer_quality"],
        required_inputs=["signal_id"],
        outputs=["tachometer"],
        does_not_prove=["speed_stability", "fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        record = context.repositories["tachometer_repository"].get_by_signal(str(parameters["signal_id"]))
        metrics = evaluate_tachometer(record)

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="tachometer_quality",
            method=self.action_card.name,
            confidence_hint=0.8,
            observed=metrics,
            supports=[
                EvidenceSupport(
                    hypothesis="tachometer_context_available",
                    support_strength=0.8 if metrics["available"] else 0.1,
                )
            ],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Tachometer presence alone does not guarantee correct order tracking or phase alignment."],
            assumptions=[],
            quality_flags=[str(metrics["quality_level"])],
            recommended_next_questions=["Can actual speed variation be quantified from tachometer data?"],
        )
        return SkillResult(output={"tachometer": metrics}, evidences=[evidence])
