"""``OrderReferenceBuilderSkill``。

诊断意图：把 GMF + 边带候选转换为 *阶次域* 参考。
后续 的 order_domain skill（angular_resampler / order_spectrum / ...）
会读取这条 evidence，与实测阶次谱做峰匹配。

边界：
- 阶次基准统一为 input_member 的速度（来自 nominal_speed）；
- ``input_speed_hz=0`` 时返回空列表；
- evidence.assumptions 必须显式标注"以名义输入速度为基准"，
  避免在变速场景下被误用。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from core.units import speed_to_hz
from dsp.planetary import build_order_reference, calculate_mesh_frequency, generate_sideband_candidates, solve_simple_planetary
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.gear_config_validator import resolve_gear_config
from skills.skill_result import SkillResult


class OrderReferenceBuilderSkill(BaseSkill):
    action_card = SkillActionCard(
        name="order_reference_builder",
        description="Build order references relative to nominal input speed.",
        diagnostic_intents=["build_order_reference"],
        evidence_targets=["order_reference"],
        required_inputs=[],
        outputs=["order_references"],
        does_not_prove=["order_peak_observed", "speed_stability_verified"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        config = resolve_gear_config(context, parameters)
        speed_map = solve_simple_planetary(config)
        mesh = calculate_mesh_frequency(config, speed_map)
        sidebands = generate_sideband_candidates(config, speed_map)
        # 阶次基准 = 名义输入转速（Hz）；nominal_speed 缺失时为 0 → 阶次表为空
        input_speed_hz = speed_to_hz(config.nominal_speed.value, config.nominal_speed.unit) if config.nominal_speed else 0.0
        orders = build_order_reference(input_speed_hz, mesh["value_hz"], sidebands)
        output = {"order_references": [x.model_dump() for x in orders]}

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="order_reference",
            method=self.action_card.name,
            confidence_hint=0.8,
            observed=output,
            supports=[EvidenceSupport(hypothesis="order_reference_available", support_strength=0.8)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Nominal-speed order references are lower confidence without tachometer verification."],
            assumptions=["Order references are normalized by the nominal input member speed."],
            quality_flags=["nominal_reference"],
            recommended_next_questions=["Is actual speed stable enough for frequency-domain analysis?"],
        )
        return SkillResult(output=output, evidences=[evidence])
