"""``GearConfigValidatorSkill``。

诊断意图：在做任何运动学计算之前，先确认齿轮配置是否完备且自洽。

输入：``context.asset_id`` 对应的 AssetRecord.gear_config。
输出：``GearConfigValidationResult``。

校验项：
1. sun_teeth / planet_teeth / ring_teeth 都不为空；
2. ring_teeth 与 sun_teeth + 2*planet_teeth 一致（不一致 → warning，不阻断）；
3. planet_count 不为空（否则 warning，影响 planet_pass 频率可靠性）；
4. fixed_member / input_member 是 sun/ring/carrier 之一；
5. nominal_speed 不为空；
6. 阶段 2 不支持 carrier_fixed → ``unsupported=True``；
7. 缺 output_member 时记 assumption。

阶段 2 边界：所有 evidence.does_not_prove 都包含 ``gear_fault``，避免 ReportAgent 误把
"配置可校验"当成"齿轮无故障"。
"""
from __future__ import annotations

from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.gear_schema import GearConfigModel, GearConfigValidationResult
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult
from core.ids import new_evidence_id
from skills.planetary_kinematics.nominal_speed_resolver import ResolvedNominalSpeed, resolve_nominal_speed_with_source


def resolve_gear_config(context: SkillExecutionContext, parameters: dict[str, object]) -> GearConfigModel:
    config, _ = resolve_gear_config_with_speed_source(context, parameters)
    return config


def resolve_gear_config_with_speed_source(
    context: SkillExecutionContext,
    parameters: dict[str, object],
) -> tuple[GearConfigModel, ResolvedNominalSpeed]:
    asset = context.repositories["asset_repository"].get(context.asset_id)
    if asset is None:
        raise ValueError(f"asset not found: {context.asset_id}")

    config = GearConfigModel.model_validate(asset.gear_config.model_dump())
    speed_ref = resolve_nominal_speed_with_source(context, parameters)
    if speed_ref.nominal_speed is not None:
        config.nominal_speed = speed_ref.nominal_speed
    return config, speed_ref


class GearConfigValidatorSkill(BaseSkill):
    """齿轮配置完整性 + 自洽性校验。"""

    action_card = SkillActionCard(
        name="gear_config_validator",
        description="Validate planetary gear configuration for downstream kinematics.",
        diagnostic_intents=["validate_physical_reference"],
        evidence_targets=["gear_config_validity"],
        required_inputs=[],
        outputs=["gear_config_validation"],
        does_not_prove=["gear_fault", "specific_fault_location"],
        contraindications=["incomplete gear geometry"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        config, speed_ref = resolve_gear_config_with_speed_source(context, parameters)

        errors: list[str] = []        # 阻断性错误
        warnings: list[str] = []      # 仅提示
        assumptions: list[str] = []   # 显式假设
        unsupported = False

        # ---- 1) 齿数完整性 -----------------------------------------------------
        if config.sun_teeth is None or config.planet_teeth is None or config.ring_teeth is None:
            errors.append("sun_teeth, planet_teeth, ring_teeth are required")
        elif config.ring_teeth != config.sun_teeth + 2 * config.planet_teeth:
            # 齿数关系是几何约束的核心，但有些非常规设计也能跑 → warning 而非 error
            warnings.append("ring_teeth != sun_teeth + 2 * planet_teeth; check geometry consistency")

        # ---- 2) planet_count 缺失 -> 影响 planet_pass_frequency 可靠性 ----------
        if config.planet_count is None:
            warnings.append("planet_count missing; planet pass frequency will be low reliability")

        # ---- 3) topology 字段 ---------------------------------------------------
        if config.fixed_member not in {"sun", "ring", "carrier"}:
            errors.append("fixed_member must be one of sun/ring/carrier")
        if config.input_member not in {"sun", "ring", "carrier"}:
            errors.append("input_member must be one of sun/ring/carrier")

        # ---- 4) nominal_speed 必填 ----------------------------------------------
        if config.nominal_speed is None:
            errors.append("nominal_speed is required for theoretical reference")
        elif speed_ref.source == "signal":
            assumptions.append("Nominal speed is signal-level operating-condition metadata.")
        if speed_ref.warning:
            warnings.append(speed_ref.warning)

        # ---- 5) 仅支持 ring/sun fixed ------------------------------------
        if config.fixed_member == "carrier":
            unsupported = True
            warnings.append("carrier fixed configuration is marked unsupported in stage2 implementation")

        # output_member 缺失不阻断 —— 仍然能解 4 个构件转速
        if config.output_member is None:
            assumptions.append("output_member omitted; downstream reference uses solved member speeds only")

        # 整体可靠性：有 errors 或 unsupported 都视为 insufficient
        reliability = "high" if not errors and not unsupported else "insufficient"
        result = GearConfigValidationResult(
            is_valid=not errors and not unsupported,
            reliability=reliability,
            unsupported=unsupported,
            normalized_config=config,
            errors=errors,
            warnings=warnings,
            assumptions=assumptions,
        )

        # 始终输出 EvidenceObject —— 即使校验失败也要留下审计痕迹
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="gear_config_validation",
            method=self.action_card.name,
            confidence_hint=0.95 if result.is_valid else 0.4,
            observed={**result.model_dump(mode="json"), **speed_ref.to_observed()},
            supports=[EvidenceSupport(hypothesis="physical_reference_is_usable", support_strength=0.9 if result.is_valid else 0.1)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Configuration validation checks plausibility, not measured operating state."],
            assumptions=assumptions,
            quality_flags=[reliability],
            recommended_next_questions=["Can member speeds and mesh frequency be solved from this configuration?"],
        )
        return SkillResult(output={**result.model_dump(mode="json"), **speed_ref.to_observed()}, evidences=[evidence])
