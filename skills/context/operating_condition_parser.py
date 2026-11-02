"""skill ``operating_condition_parser``：运行工况（标称转速）解析。

定位（v2 重构后）
------------------
本 skill 是 **deterministic 前置**，由 ``start_session_atomic`` 自动触发，
**不在 LLM controller 的 tool 列表里**。

行为
----
- 从 ``gear_config.nominal_speed`` 抽 ``{member, value, unit, speed_hz}``
  并统一换算到 Hz（rpm → 1/60 等）。
- 无标称转速时不抛错，但 emit refutes 给 ``tach_or_speed_reference_error``
  作为弱反证（强度 0.3）—— 无标称转速 ≠ tach 错误，但等价于"转速参考缺失"。

不实现的（与历史 docstring 不符的承诺）
----------------------------------------
- ``speed_variability_pct`` / ``load_variability_pct``: 这些需要实际 tach 信号或
  载荷传感器数据，不在本 skill 的元数据视野内。归属 ``tachometer_quality_check``
  + ``speed_variation_check`` 这条链。
"""

from __future__ import annotations

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.nominal_speed_resolver import resolve_nominal_speed_with_source
from skills.skill_result import SkillResult


class OperatingConditionParserSkill(BaseSkill):
    action_card = SkillActionCard(
        name="operating_condition_parser",
        description="Extract nominal operating speed from asset metadata and normalize to Hz.",
        diagnostic_intents=["parse_operating_condition"],
        evidence_targets=["operating_condition"],
        required_inputs=[],
        outputs=["operating_condition"],
        does_not_prove=["gear_fault", "measured_speed_accuracy"],
        recommended_followups=[],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        asset = context.repositories["asset_repository"].get(context.asset_id)
        if asset is None:
            raise ValueError(f"asset not found: {context.asset_id}")

        speed_ref = resolve_nominal_speed_with_source(context, parameters)
        nominal_speed = None
        speed_available = False
        warnings: list[str] = []
        assumptions: list[str] = []

        if speed_ref.nominal_speed is not None:
            ns = speed_ref.nominal_speed
            unit = (ns.unit or "").lower().strip()
            if unit == "rpm":
                speed_hz = ns.value / 60.0
            elif unit == "rad_per_sec":
                speed_hz = ns.value / (2.0 * 3.141592653589793)
            elif unit in ("hz", "rps"):
                speed_hz = float(ns.value)
            else:
                speed_hz = None
                warnings.append(f"Unknown speed unit '{ns.unit}', cannot convert to Hz")
            nominal_speed = {
                "member": ns.member,
                "value": ns.value,
                "unit": ns.unit,
                "speed_hz": speed_hz,
            }
            speed_available = speed_hz is not None
            if speed_available:
                if speed_ref.source == "signal":
                    assumptions.append("Nominal speed is signal-level operating-condition metadata.")
                else:
                    assumptions.append(f"Nominal speed from legacy asset config: {ns.value} {ns.unit} on {ns.member}.")
        else:
            warnings.append("No nominal speed defined in signal metadata or legacy asset gear_config. Kinematic calculations will be limited.")
        if speed_ref.warning and speed_ref.source != "missing":
            warnings.append(speed_ref.warning)

        output = {
            "speed_available": speed_available,
            "nominal_speed": nominal_speed,
            "nominal_speed_source": speed_ref.source,
            "nominal_speed_source_path": speed_ref.source_path,
            "fallback_used": speed_ref.fallback_used,
            "warnings": warnings,
            "assumptions": assumptions,
        }

        if speed_available:
            supports = [
                EvidenceSupport(
                    hypothesis="kinematic_calculation_feasible",
                    support_strength=0.85,
                )
            ]
            refutes: list[EvidenceSupport] = []
        else:
            supports = []
            refutes = [
                EvidenceSupport(
                    hypothesis="tach_or_speed_reference_error",
                    support_strength=0.3,
                )
            ]

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="operating_condition",
            method=self.action_card.name,
            confidence_hint=0.85 if speed_available else 0.3,
            observed=output,
            supports=supports,
            refutes=refutes,
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Operating condition is parsed from signal-level metadata or legacy asset metadata, not from an actual measured speed curve.",
                "Actual speed may deviate from nominal due to load variation.",
            ],
            assumptions=assumptions,
            quality_flags=["speed_available" if speed_available else "speed_missing"],
            recommended_next_questions=[
                "Is a tachometer or RPM curve signal available to provide measured speed?"
            ] if not speed_available else [],
        )
        return SkillResult(output=output, evidences=[evidence])
