"""阶段 2 skill：``SaturationCheckSkill``。

诊断意图：识别传感器削顶 / ADC 饱和 / 长平台等会让频谱与包络谱
产生假冲击证据的情况。

阈值：clipping_ratio > 1% 或 flatline_ratio > 50% → ``saturation_flag=True``。
具体数值见 ``configs/quality.yaml.quality.saturation``。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from data.preprocessing.signal_reader import SignalReader
from dsp.quality import compute_saturation_metrics
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class SaturationCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="saturation_check",
        description="Detect clipping and flatline artifacts.",
        diagnostic_intents=["check_sensor_validity"],
        evidence_targets=["saturation_quality"],
        required_inputs=["signal_id"],
        outputs=["saturation"],
        does_not_prove=["gear_fault"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        signal = context.repositories["signal_repository"].get(str(parameters["signal_id"]))
        data = SignalReader(context.repositories["object_store"]).read(signal.file_uri)
        metrics = compute_saturation_metrics(data)

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="saturation_quality",
            method=self.action_card.name,
            confidence_hint=0.9,
            observed=metrics,
            supports=[
                EvidenceSupport(
                    hypothesis="sensor_signal_is_usable",
                    support_strength=0.85 if not metrics["saturation_flag"] else 0.1,
                )
            ],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Clipping detection does not isolate mechanical source or severity."],
            assumptions=[],
            quality_flags=[str(metrics["quality_level"])],
            recommended_next_questions=["Is the signal statistically stationary enough for frequency-domain evidence?"],
        )
        return SkillResult(output={"saturation": metrics}, evidences=[evidence])
