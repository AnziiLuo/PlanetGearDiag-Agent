"""``SpeedRelationSolverSkill``。

诊断意图：给定 AssetRepository 中的齿轮配置 + nominal_speed，
通过 ``dsp.planetary.solve_simple_planetary`` 解出 4 个构件的 Hz 转速。

边界：
- 速度内部统一 Hz，并保留正负号（``planet_spin`` 通常为负）；
- 仅在 nominal_speed 已知时执行，否则 evidence.support 应被压低；
- 不做实测 tachometer 的速度叠加。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from dsp.planetary import build_member_speeds, solve_simple_planetary
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.gear_config_validator import resolve_gear_config
from skills.skill_result import SkillResult


class SpeedRelationSolverSkill(BaseSkill):
    action_card = SkillActionCard(
        name="speed_relation_solver",
        description="Solve member speed relations for a simple planetary gearbox.",
        diagnostic_intents=["build_kinematic_reference"],
        evidence_targets=["member_speed_reference"],
        required_inputs=[],
        outputs=["member_speeds"],
        does_not_prove=["gear_fault", "measured_peak_present"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        config = resolve_gear_config(context, parameters)
        speed_map = solve_simple_planetary(config)
        member_speeds = build_member_speeds(speed_map)
        output = {"member_speeds": [x.model_dump() for x in member_speeds]}

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="member_speed_reference",
            method=self.action_card.name,
            confidence_hint=0.9,
            observed=output,
            supports=[EvidenceSupport(hypothesis="kinematic_reference_available", support_strength=0.9)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Uses nominal speed or fixed-member assumptions rather than measured tachometer data."],
            assumptions=["Internal speed representation is Hz and preserves sign."],
            quality_flags=["reference_only"],
            recommended_next_questions=["What is the expected gear mesh frequency under this speed relation?"],
        )
        return SkillResult(output=output, evidences=[evidence])
