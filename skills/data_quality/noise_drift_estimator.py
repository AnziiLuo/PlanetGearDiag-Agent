"""阶段 2 skill：``NoiseDriftEstimatorSkill``。

诊断意图：估计基础噪声底 + 漂移幅度。

阶段 2 只输出最简指标（``mean_abs_max`` / ``std_max``）；不做去噪、不做工频检测。
后续 stage 5+ 会扩展为基于 PSD 的 powerline_interference / 1/f drift 检测。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from data.preprocessing.signal_reader import SignalReader
from dsp.quality import estimate_noise_and_drift
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class NoiseDriftEstimatorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="noise_drift_estimator",
        description="Estimate basic noise and drift levels from raw data.",
        diagnostic_intents=["estimate_noise_floor"],
        evidence_targets=["noise_drift_quality"],
        required_inputs=["signal_id"],
        outputs=["noise_drift"],
        does_not_prove=["gear_fault"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        signal = context.repositories["signal_repository"].get(str(parameters["signal_id"]))
        data = SignalReader(context.repositories["object_store"]).read(signal.file_uri)
        metrics = estimate_noise_and_drift(data)

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="noise_drift_quality",
            method=self.action_card.name,
            confidence_hint=0.75,
            observed=metrics,
            supports=[EvidenceSupport(hypothesis="noise_floor_estimated", support_strength=0.75)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["This is a simple statistical estimate and not a denoising or source-separation result."],
            assumptions=[],
            quality_flags=["basic_estimate"],
            recommended_next_questions=["Are speed stability and stationarity sufficient for classical spectral methods?"],
        )
        return SkillResult(output={"noise_drift": metrics}, evidences=[evidence])
