"""``SidebandCandidateGeneratorSkill``。

诊断意图：基于 Willis 解出的 4 个构件转速，生成边带候选频率，分两组：
1. 运动学 / 传递路径调制候选（carrier_frequency / sun_relative_to_carrier /
   planet_spin_frequency_abs / planet_pass_frequency）——健康行星箱也存在；
2. 按构件命名的局部故障特征频率（sun_local_fault / planet_local_fault /
   planet_local_fault_2x / ring_local_fault，即 Feng-Zuo LFCF）——用于把实测峰
   判别到具体故障构件。
后续频谱 / 倒谱 / 包络谱 skill 会读取这些候选 + GMF，做峰匹配。

边界：
- 候选只是 *物理推导值*，evidence.does_not_prove 含 ``sideband_peak_observed``；
- planet_count 缺失时 planet_pass / sun_local_fault / ring_local_fault 输出 0，
  reliability 标 ``insufficient``，由 geometry_uncertainty_checker 整体降权。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from dsp.planetary import generate_fault_characteristic_frequencies, generate_sideband_candidates, solve_simple_planetary
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.gear_config_validator import resolve_gear_config
from skills.skill_result import SkillResult


class SidebandCandidateGeneratorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="sideband_candidate_generator",
        description="Generate candidate sideband spacings from planetary kinematics.",
        diagnostic_intents=["build_sideband_reference"],
        evidence_targets=["sideband_candidate_reference"],
        required_inputs=[],
        outputs=["sideband_candidates"],
        does_not_prove=["sideband_peak_observed", "gear_fault"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        config = resolve_gear_config(context, parameters)
        speed_map = solve_simple_planetary(config)
        # 运动学 / 传递路径调制候选（carrier / sun_rel / planet_spin / planet_pass）
        kinematic = generate_sideband_candidates(config, speed_map)
        # 按构件命名的局部故障特征频率（sun/planet/ring LFCF + 2x planet）——
        # 合并进 sideband_candidates 后, gmf_sideband_detector / peak_to_theory_matcher /
        # envelope_spectrum 才能把实测峰对到具体故障构件而非仅 carrier/planet_pass。
        fault = generate_fault_characteristic_frequencies(config, speed_map)
        candidates = kinematic + fault
        output = {"sideband_candidates": [x.model_dump() for x in candidates]}

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="sideband_candidate_reference",
            method=self.action_card.name,
            confidence_hint=0.85,
            observed=output,
            supports=[EvidenceSupport(hypothesis="sideband_reference_available", support_strength=0.85)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Candidate spacing values depend on modeling assumptions and do not confirm measured modulation.",
                "Fault LFCF (sun/planet/ring) require correct tooth counts; sun/ring also assume equal planet load sharing.",
            ],
            assumptions=[
                "Planet pass frequency uses abs(carrier_speed) * planet_count.",
                "Fault LFCF use Feng-Zuo definitions: sun=N*fm/Zs, planet=fm/Zp (and 2fm/Zp), ring=N*fm/Zr.",
            ],
            quality_flags=["reference_only"],
            recommended_next_questions=["What order-domain references correspond to the current speed assumptions?"],
        )
        return SkillResult(output=output, evidences=[evidence])
