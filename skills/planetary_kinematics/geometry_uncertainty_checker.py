"""阶段 2 skill：``GeometryUncertaintyCheckerSkill``。

诊断意图：评估齿轮配置的不确定性，给出最终 reliability 等级。
``ContextAgent`` 会把它的输出作为 ``TheoreticalReference.reliability``。

判断逻辑：
- ``planet_count`` 缺失 → reliability=medium，并给出 warning；
- ``nominal_speed`` 缺失 → reliability=insufficient，频率/阶次参考整体不可用；
- ``output_member`` 缺失 → 不影响 reliability，但记 assumption；

阶段 2 这一层的存在很关键 —— 它阻止 PlannerAgent 在配置不全时还硬上频域 skill。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.gear_config_validator import resolve_gear_config
from skills.skill_result import SkillResult


class GeometryUncertaintyCheckerSkill(BaseSkill):
    action_card = SkillActionCard(
        name="geometry_uncertainty_checker",
        description="Check geometry completeness and reliability of theoretical references.",
        diagnostic_intents=["assess_reference_reliability"],
        evidence_targets=["geometry_uncertainty"],
        required_inputs=[],
        outputs=["reliability", "warnings", "assumptions"],
        does_not_prove=["measured_response_reliable", "gear_fault"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        config = resolve_gear_config(context, parameters)
        warnings: list[str] = []
        assumptions: list[str] = []
        reliability = "high"

        # planet_count 缺失：影响 planet_pass_frequency，但运动学其余部分仍可信
        if config.planet_count is None:
            reliability = "medium"
            warnings.append("planet_count missing; planet-pass-related references are reduced in reliability")

        # nominal_speed 缺失：阶次 / GMF / 边带全部不能算 → 整体降到 insufficient
        if config.nominal_speed is None:
            reliability = "insufficient"
            warnings.append("nominal_speed missing; frequency and order references are unavailable")

        # output_member 缺失：不影响数值，但需要显式记假设
        if config.output_member is None:
            assumptions.append("output_member missing; downstream interpretation should rely on member speed table only")

        output = {"reliability": reliability, "warnings": warnings, "assumptions": assumptions}
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="geometry_uncertainty",
            method=self.action_card.name,
            confidence_hint=0.85,
            observed=output,
            supports=[EvidenceSupport(hypothesis="reference_reliability_assessed", support_strength=0.85)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Reliability is based on metadata completeness rather than measured kinematic consistency."],
            assumptions=assumptions,
            quality_flags=[reliability],
            recommended_next_questions=["Which warnings or contraindications should gate downstream tool selection?"],
        )
        return SkillResult(output=output, evidences=[evidence])
