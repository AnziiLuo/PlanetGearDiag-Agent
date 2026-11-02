"""阶段 2 skill：``SamplingCheckSkill``。

诊断意图：判断采样率 / 时长 / 频率分辨率是否足以支撑后续频域 / 阶次域分析。

阶段 2 简化版只检查"sampling_rate_hz > 0 且 duration_sec >= 1.0"；
``configs/quality.yaml.quality.sampling.safety_factor`` 与 GMF 谐波的对比将在
阶段 3+ 加入（届时 TheoreticalReference 已经存在）。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from dsp.quality import compute_sampling_metrics
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class SamplingCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="sampling_check",
        description="Evaluate sampling rate and duration sufficiency.",
        diagnostic_intents=["check_sampling_quality"],
        evidence_targets=["sampling_quality"],
        required_inputs=["signal_id"],
        outputs=["sampling"],
        does_not_prove=["gear_fault", "measured_peak_validity"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        signal = context.repositories["signal_repository"].get(str(parameters["signal_id"]))
        # 阶段 1 的 SignalRecord 没有持久化样本数 —— 用 duration*fs 反推
        sample_count = int(round(signal.duration_sec * signal.sampling_rate_hz))
        metrics = compute_sampling_metrics(sample_count, signal.sampling_rate_hz)

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="sampling_quality",
            method=self.action_card.name,
            confidence_hint=0.95,
            observed=metrics,
            supports=[
                EvidenceSupport(
                    hypothesis="frequency_domain_analysis_possible",
                    support_strength=0.8 if metrics["sampling_sufficient"] else 0.2,
                )
            ],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Sampling sufficiency is a prerequisite check, not evidence of a fault or a valid diagnosis."],
            assumptions=[],
            quality_flags=[str(metrics["quality_level"])],
            recommended_next_questions=["Does the raw signal contain missing values or clipping that would invalidate spectral evidence?"],
        )
        return SkillResult(output={"sampling": metrics}, evidences=[evidence])
