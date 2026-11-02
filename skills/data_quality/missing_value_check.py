"""阶段 2 skill：``MissingValueCheckSkill``。

诊断意图：检测信号中的 NaN / Inf 比例。
比例超阈值（默认 0.01）将通过 QualityAgent 在 contraindications 中登记，阻止
后续 frequency_domain / envelope skill 直接使用原始数据。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from data.preprocessing.signal_reader import SignalReader
from dsp.quality import compute_missing_metrics
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class MissingValueCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="missing_value_check",
        description="Check NaN/Inf ratios in the raw signal.",
        diagnostic_intents=["check_data_integrity"],
        evidence_targets=["missing_value_quality"],
        required_inputs=["signal_id"],
        outputs=["missing"],
        does_not_prove=["gear_fault"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        signal = context.repositories["signal_repository"].get(str(parameters["signal_id"]))
        # 整段读取；阶段 3+ 长信号场景下会换成 chunk_reader 流式扫描
        reader = SignalReader(context.repositories["object_store"])
        data = reader.read(signal.file_uri)
        metrics = compute_missing_metrics(data)

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="missing_value_quality",
            method=self.action_card.name,
            confidence_hint=0.95,
            observed=metrics,
            supports=[
                EvidenceSupport(
                    hypothesis="raw_data_integrity_acceptable",
                    support_strength=0.9 if metrics["missing_ratio"] == 0 else 0.3,
                )
            ],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Missing-value checks do not evaluate stationarity, speed stability, or fault evidence."],
            assumptions=[],
            quality_flags=[str(metrics["quality_level"])],
            recommended_next_questions=["Does the signal show clipping or long flat segments?"],
        )
        return SkillResult(output={"missing": metrics}, evidences=[evidence])
