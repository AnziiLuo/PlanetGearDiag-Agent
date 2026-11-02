"""skill ``metadata_validator``：元数据完整性 + 物理合理性校验。

定位（v2 重构后）
------------------
本 skill 是 **deterministic 前置**，由 ``start_session_atomic`` 自动触发，
**不在 LLM controller 的 tool 列表里**。LLM 不能调它，也不需要知道它存在。

行为
----
- ``errors`` 致命级：缺 ``asset_name`` / ``gear_config`` / ``fixed_member`` /
  ``input_member`` / ``signal_ids`` / ``fs <= 0`` / ``channel_count < 1`` /
  齿数超出物理合理区间 / planet_count 超出物理合理区间。
- ``warnings`` 非致命：缺 ``sun_teeth`` / ``ring_teeth`` / ``planet_teeth`` /
  ``planet_count`` 但其他关键字段在的情形。

输出 evidence
-------------
- ``is_valid=True`` → supports ``context_metadata_sufficient_for_diagnosis``，
  refutes 为空。
- ``is_valid=False`` → supports 为空，**refutes 全部 4 类 gear/bearing local fault**
  —— metadata 缺关键字段时这些假设根本无法可靠判定，必须反向降权。
"""

from __future__ import annotations

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


# 物理合理性区间（基于工业行星齿轮箱常见取值）
_SUN_TEETH_RANGE = (10, 200)
_RING_TEETH_RANGE = (10, 500)
_PLANET_TEETH_RANGE = (10, 200)
_PLANET_COUNT_RANGE = (2, 8)


class MetadataValidatorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="metadata_validator",
        description="Validate that asset and signal metadata are complete and physically plausible.",
        diagnostic_intents=["validate_context_completeness", "validate_physical_plausibility"],
        evidence_targets=["metadata_completeness"],
        required_inputs=[],
        outputs=["metadata_validation"],
        does_not_prove=["gear_fault", "specific_fault_location"],
        recommended_followups=[],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        asset = context.repositories["asset_repository"].get(context.asset_id)
        if asset is None:
            raise ValueError(f"asset not found: {context.asset_id}")

        errors: list[str] = []
        warnings: list[str] = []

        if not asset.asset_name:
            errors.append("asset_name is missing")

        gc = asset.gear_config
        if gc is None:
            errors.append("gear_config is missing")
        else:
            if gc.fixed_member is None:
                errors.append("gear_config.fixed_member is missing")
            if gc.input_member is None:
                errors.append("gear_config.input_member is missing")

            for field_name, value, (lo, hi) in (
                ("sun_teeth", gc.sun_teeth, _SUN_TEETH_RANGE),
                ("ring_teeth", gc.ring_teeth, _RING_TEETH_RANGE),
                ("planet_teeth", gc.planet_teeth, _PLANET_TEETH_RANGE),
            ):
                if value is None:
                    warnings.append(f"gear_config.{field_name} is missing")
                elif not (lo <= value <= hi):
                    errors.append(
                        f"gear_config.{field_name}={value} outside plausible range [{lo}, {hi}]"
                    )

            if gc.planet_count is None:
                warnings.append("gear_config.planet_count is missing")
            elif not (_PLANET_COUNT_RANGE[0] <= gc.planet_count <= _PLANET_COUNT_RANGE[1]):
                errors.append(
                    f"gear_config.planet_count={gc.planet_count} outside plausible range "
                    f"[{_PLANET_COUNT_RANGE[0]}, {_PLANET_COUNT_RANGE[1]}]"
                )

        if not context.signal_ids:
            errors.append("no signal_ids associated with this session")
        else:
            for sid in context.signal_ids:
                sig = context.repositories["signal_repository"].get(sid)
                if sig is None:
                    errors.append(f"signal {sid} not found")
                    continue
                if sig.sampling_rate_hz <= 0:
                    errors.append(f"signal {sid} has invalid sampling_rate_hz={sig.sampling_rate_hz}")
                if sig.channel_count is not None and sig.channel_count < 1:
                    errors.append(f"signal {sid} has invalid channel_count={sig.channel_count}")

        is_valid = len(errors) == 0
        reliability = "high" if is_valid and not warnings else ("medium" if is_valid else "low")

        output = {
            "is_valid": is_valid,
            "reliability": reliability,
            "errors": errors,
            "warnings": warnings,
        }

        # Path A: refutes 由 skill 根据 is_valid 切换 emit，不依赖 ontology
        if is_valid:
            supports = [
                EvidenceSupport(
                    hypothesis="context_metadata_sufficient_for_diagnosis",
                    support_strength=0.9,
                )
            ]
            refutes: list[EvidenceSupport] = []
        else:
            supports = []
            refutes = [
                EvidenceSupport(hypothesis="sun_gear_local_fault", support_strength=0.5),
                EvidenceSupport(hypothesis="ring_gear_local_fault", support_strength=0.5),
                EvidenceSupport(hypothesis="planet_gear_local_fault", support_strength=0.5),
                EvidenceSupport(hypothesis="planet_bearing_fault", support_strength=0.4),
            ]

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="metadata_completeness",
            method=self.action_card.name,
            confidence_hint=0.9 if is_valid else 0.3,
            observed=output,
            supports=supports,
            refutes=refutes,
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Validates presence + plausibility of metadata fields; does not verify signal quality or calibration.",
            ],
            assumptions=["Asset and signal records are accurately submitted at ingest time."],
            quality_flags=[reliability],
            recommended_next_questions=[
                "Is the operating condition (speed, load) known for this session?"
            ] if not errors else [
                "Please correct or supplement the metadata fields flagged in errors before continuing.",
            ],
        )
        return SkillResult(output=output, evidences=[evidence])
