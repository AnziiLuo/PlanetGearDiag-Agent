"""``MeshFrequencyCalculatorSkill``。

诊断意图：建立 GMF 与谐波参考。后续 stage 3+ 的 frequency_domain skill
（fft / cepstrum / peak_to_theory_matcher）会读取这条 evidence 来做峰匹配。

边界：GMF 是 *理论值*，evidence.does_not_prove 必须包含
``gmf_peak_observed`` —— 仅有理论 GMF 不能推出实测频谱里有对应峰。

``max_gmf_harmonic`` 缺省值从
``configs/dsp_thresholds.yaml.planetary_kinematics.default_max_harmonic``
读取，caller 显式传值仍然优先。
"""
from __future__ import annotations

from core.config import get_planetary_default_max_harmonic
from core.ids import new_evidence_id
from dsp.planetary import calculate_mesh_frequency, solve_simple_planetary
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.gear_config_validator import resolve_gear_config
from skills.skill_result import SkillResult


class MeshFrequencyCalculatorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="mesh_frequency_calculator",
        description="Calculate theoretical GMF and harmonics.",
        diagnostic_intents=["build_frequency_reference"],
        evidence_targets=["mesh_frequency_reference"],
        required_inputs=["max_gmf_harmonic"],
        outputs=["mesh_frequency"],
        does_not_prove=["gmf_peak_observed", "gear_fault", "fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        # 简化做法：每次都重新解一遍 Willis 方程；接入
        # ``ContextStore`` 之后，可以直接复用最新 reference 结果。
        harmonic_count = int(parameters.get("max_gmf_harmonic", get_planetary_default_max_harmonic(default=5)))
        config = resolve_gear_config(context, parameters)
        speed_map = solve_simple_planetary(config)
        mesh_frequency = calculate_mesh_frequency(config, speed_map, harmonic_count=harmonic_count)

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="mesh_frequency_reference",
            method=self.action_card.name,
            confidence_hint=0.9,
            observed=mesh_frequency,
            supports=[EvidenceSupport(hypothesis="mesh_reference_available", support_strength=0.9)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Theoretical mesh frequency is not evidence that a corresponding measured peak exists."],
            assumptions=["GMF uses absolute relative speed between sun and carrier multiplied by sun teeth count."],
            quality_flags=["reference_only"],
            recommended_next_questions=["Which sideband spacings are physically plausible around GMF?"],
        )
        return SkillResult(output={"mesh_frequency": mesh_frequency}, evidences=[evidence])
