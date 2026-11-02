"""``willis_solver`` —— 把 Willis 方程显式暴露成一个 skill。

规划要求 ``willis_solver`` 独立存在，因为它和 ``speed_relation_solver``
关注的问题略有不同：

* ``speed_relation_solver`` 假设 *已经有 GearConfig* 和 *nominal speed*，输出 4 个
  member 的转速；
* ``willis_solver`` 更像一个**纯计算器**：用户在调试或参数实验时可以直接传齿数 +
  两个已知速度（任意 member），让它解出剩下的速度。

两者底层都调用 ``dsp.planetary.solve_simple_planetary``，但 willis_solver 不读
AssetRepository，免去 fixture 维护成本，便于 evaluator / human study 直接调用。
"""
from __future__ import annotations

from typing import Any

from core.ids import new_evidence_id
from dsp.planetary import build_member_speeds, solve_simple_planetary
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.gear_schema import GearConfigModel, NominalSpeed
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


WILLIS_SOLVER_ACTION_CARD = SkillActionCard(
    name="willis_solver",
    description=(
        "Solve the Willis (planetary) equation in pure-computation mode without "
        "depending on AssetRepository. Useful for parameter sweeps and stage-2 evaluators."
    ),
    diagnostic_intents=["build_kinematic_reference", "explore_speed_relations"],
    evidence_targets=["member_speed_reference"],
    required_inputs=["sun_teeth", "planet_teeth", "ring_teeth"],
    outputs=["member_speeds"],
    does_not_prove=["gear_fault", "measured_peak_present"],
)


class WillisSolverSkill(BaseSkill):
    """直接暴露 Willis 方程的简单 skill。

    输入参数（可任选其中两个 member 速度）::

        {
          "sun_teeth": 34,
          "planet_teeth": 36,
          "ring_teeth": 106,
          "planet_count": 4,                     # 可选
          "fixed_member": "ring",                 # 可选；默认 "ring"
          "input_member": "sun",                  # 可选；默认 "sun"
          "nominal_speed": {                      # 可选；缺失时尝试从 fixed=0 推导
              "member": "sun",
              "value": 0,
              "unit": "rpm"
          }
        }
    """

    action_card = WILLIS_SOLVER_ACTION_CARD

    def run(self, context: SkillExecutionContext, parameters: dict[str, Any]) -> SkillResult:
        # 把扁平参数包装成 GearConfigModel，复用 dsp.planetary 的实现，避免重复公式。
        config = GearConfigModel(
            sun_teeth=int(parameters["sun_teeth"]),
            planet_teeth=int(parameters["planet_teeth"]),
            ring_teeth=int(parameters["ring_teeth"]),
            planet_count=int(parameters["planet_count"]) if parameters.get("planet_count") else None,
            fixed_member=str(parameters.get("fixed_member", "ring")),
            input_member=str(parameters.get("input_member", "sun")),
            output_member=str(parameters.get("output_member", "carrier")),
            nominal_speed=NominalSpeed.model_validate(parameters["nominal_speed"])
            if parameters.get("nominal_speed")
            else None,
        )

        speed_map = solve_simple_planetary(config)
        member_speeds = build_member_speeds(speed_map)
        output = {"member_speeds": [m.model_dump() for m in member_speeds]}

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="member_speed_reference",
            method=self.action_card.name,
            confidence_hint=0.9,
            observed=output,
            supports=[
                EvidenceSupport(
                    hypothesis="kinematic_reference_available",
                    support_strength=0.9,
                )
            ],
            does_not_prove=list(self.action_card.does_not_prove),
            limitations=[
                "Solves planetary kinematics from nominal/fixed-member speeds; "
                "does not use measured tachometer data.",
            ],
            assumptions=[
                "Single-stage simple planetary gear.",
                "Positive speed follows input member convention.",
            ],
            quality_flags=["reference_only"],
        )
        return SkillResult(output=output, evidences=[evidence])
