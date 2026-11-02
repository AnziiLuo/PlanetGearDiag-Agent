"""阶段 2 skill：``SpeedVariationCheckSkill``。

诊断意图：判断当前信号属于稳速 / 低波动 / 变速哪种工况。
没有 tachometer 时自动返回 ``unknown`` 并补一条 warning，
让 QualityAgent 在 contraindications 中登记
``high_confidence_order_analysis_requires_tachometer_or_speed_estimate``。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from dsp.speed import evaluate_speed_variation
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class SpeedVariationCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="speed_variation_check",
        description="Estimate speed condition using nominal or tachometer data.",
        diagnostic_intents=["check_speed_variation"],
        evidence_targets=["speed_variation_quality"],
        required_inputs=["signal_id"],
        outputs=["speed_variation"],
        does_not_prove=["stationarity", "gear_fault"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        # I1 (PoC改进建议): 顶层 signal_id 与 signal_selection.signal_id 都接受, 缺失给可读错误。
        signal_id = parameters.get("signal_id") or (parameters.get("signal_selection") or {}).get("signal_id")
        if not signal_id:
            raise ValueError("signal_id is required (top-level or inside signal_selection)")
        # tachometer_repository 在 SignalAgent.run_skill 中注入；缺失时返回 None 走 unknown 分支
        record = context.repositories["tachometer_repository"].get_by_signal(str(signal_id))
        metrics = evaluate_speed_variation(record)

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="speed_variation_quality",
            method=self.action_card.name,
            confidence_hint=0.8,
            observed=metrics,
            supports=[EvidenceSupport(hypothesis="speed_condition_assessed", support_strength=0.8)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Nominal-speed fallback cannot verify true operating speed stability."],
            assumptions=["If tachometer is absent, source is marked nominal and condition remains unknown."],
            quality_flags=[str(metrics["speed_condition"])],
            recommended_next_questions=["Which analysis domains remain recommended under the current speed condition?"],
        )
        return SkillResult(output={"speed_variation": metrics}, evidences=[evidence])
