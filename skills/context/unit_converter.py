"""skill ``unit_converter``：单位规范化（吸收 unit_consistency_check 功能）。

定位（v2 重构后）
------------------
本 skill 是 **deterministic 前置**，由 ``start_session_atomic`` 自动触发，
**不在 LLM controller 的 tool 列表里**。

行为
----
- 把 nominal_speed → Hz（rpm/rps/hz/rad_per_sec 任一）。
- 把 signal_unit 归一化到 g 的标尺系数（不实际乘原始信号，只算 scale）。
- 单一白名单（合并了之前的 unit_consistency_check 与 unit_converter 的两份不一致白名单）：
  vendor-specific 但物理合理的单位（v / mv / eu / mm/s / um）pass-through + warning，
  完全不认识的单位 → issues（致命）。

输出 evidence
-------------
- 单位识别成功 + 无致命 issues → supports ``units_normalized_for_diagnostic_reference``
- 任何致命 issues → refutes ``gear_config_input_error``（弱反证 0.3）

TODO（下游 PR）
---------------
``scale_to_canonical`` 目前只算系数，下游 skill（envelope_spectrum / welch_psd 等）
还没消费它。后续需要在 SignalReader / Resolver 层根据黑板上的 ``signal_normalization``
字段做 ``data *= scale``。
"""

from __future__ import annotations

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.nominal_speed_resolver import resolve_nominal_speed_with_source
from skills.skill_result import SkillResult


class UnitConverterSkill(BaseSkill):
    action_card = SkillActionCard(
        name="unit_converter",
        description="Convert speed and signal units to canonical (Hz + g) and flag unknown units.",
        diagnostic_intents=["normalize_units", "prepare_physical_reference", "verify_unit_consistency"],
        evidence_targets=["unit_conversion"],
        required_inputs=[],
        outputs=["unit_conversion"],
        does_not_prove=["calibration_verified", "gear_fault"],
        recommended_followups=[],
    )

    # 标准物理单位 → 转 g / 转 Hz 的精确换算系数
    _SPEED_TO_HZ: dict[str, float] = {
        "hz": 1.0,
        "rps": 1.0,
        "rpm": 1.0 / 60.0,
        "rad_per_sec": 1.0 / (2.0 * 3.141592653589793),
    }
    _SIGNAL_TO_G: dict[str, float] = {
        "g": 1.0,
        "m/s2": 1.0 / 9.80665,
        "m/s^2": 1.0 / 9.80665,
        "m/s**2": 1.0 / 9.80665,
        "ms-2": 1.0 / 9.80665,
    }

    # 已识别但不做物理换算的"vendor-specific 单位"。出现 → warning 不 issue。
    # 包括电压输出（待校准）、工程单位、速度/位移传感器（后续 PR 可扩换算）。
    _PASS_THROUGH_SIGNAL_UNITS: set[str] = {"v", "mv", "eu", "mm/s", "inch/s", "um", "mil"}

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        asset = context.repositories["asset_repository"].get(context.asset_id)
        if asset is None:
            raise ValueError(f"asset not found: {context.asset_id}")

        conversions: dict[str, object] = {"signals": []}
        warnings: list[str] = []
        issues: list[str] = []  # 致命级，触发 refutes

        # 1) signal units + signal-scoped nominal speed
        for sid in context.signal_ids:
            signal = context.repositories["signal_repository"].get(sid)
            if signal is None:
                continue
            raw = (signal.signal_unit or "")
            unit = raw.lower().strip()
            item: dict[str, object] = {"signal_id": sid, "source_unit": raw}
            factor = self._SIGNAL_TO_G.get(unit)
            if factor is not None:
                item["canonical_unit"] = "g"
                item["scale_to_canonical"] = factor
            elif unit in self._PASS_THROUGH_SIGNAL_UNITS:
                item["canonical_unit"] = raw
                item["scale_to_canonical"] = 1.0
                warnings.append(
                    f"Signal {sid}: vendor-specific unit '{raw}' passed through; "
                    f"calibration should be verified before quantitative claims."
                )
            else:
                item["canonical_unit"] = raw
                item["scale_to_canonical"] = 1.0
                # A5: 未知单位标 unit_unverified —— ±126 标 "g" 还是 "m/s²" 直接
                # 影响严重度语义, severity_calibrator 据此对输出降级。
                item["unit_unverified"] = True
                issues.append(f"Signal {sid}: unrecognized signal_unit '{raw}'")
            speed_ref = resolve_nominal_speed_with_source(context, {**parameters, "signal_id": sid})
            if speed_ref.nominal_speed is not None:
                speed = speed_ref.nominal_speed
                speed_unit = (speed.unit or "").lower().strip()
                speed_factor = self._SPEED_TO_HZ.get(speed_unit)
                if speed_factor is None:
                    issues.append(f"Signal {sid}: unsupported nominal speed unit '{speed.unit}' (expect rpm/rps/hz/rad_per_sec)")
                else:
                    speed_hz = float(speed.value) * speed_factor
                    item["nominal_speed_hz"] = speed_hz
                    item["nominal_speed_source"] = speed_ref.source
                    item["nominal_speed_source_path"] = speed_ref.source_path
                    item["nominal_speed_source_unit"] = speed.unit
                    if "nominal_speed_hz" not in conversions:
                        conversions["nominal_speed_hz"] = speed_hz
                        conversions["nominal_speed_source_unit"] = speed.unit
                        conversions["nominal_speed_source"] = speed_ref.source
                if speed_ref.warning:
                    warnings.append(f"Signal {sid}: {speed_ref.warning}")
            conversions["signals"].append(item)

        conversions["warnings"] = warnings
        conversions["issues"] = issues
        is_consistent = len(issues) == 0
        # A5: 任一信号单位未验证 → 顶层标记, 供 severity_calibrator 降级消费。
        unit_unverified = any(
            isinstance(item, dict) and item.get("unit_unverified") for item in conversions["signals"]
        )
        conversions["unit_unverified"] = unit_unverified

        if is_consistent:
            supports = [
                EvidenceSupport(
                    hypothesis="units_normalized_for_diagnostic_reference",
                    support_strength=0.8 if not warnings else 0.6,
                )
            ]
            refutes: list[EvidenceSupport] = []
        else:
            supports = []
            refutes = [
                EvidenceSupport(hypothesis="gear_config_input_error", support_strength=0.3),
            ]

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="unit_conversion",
            method=self.action_card.name,
            confidence_hint=0.85 if is_consistent else 0.4,
            observed=conversions,
            supports=supports,
            refutes=refutes,
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Unit conversion only verifies known unit strings; calibration accuracy is not verified.",
                "scale_to_canonical is computed but not yet applied to raw signal data (downstream PR).",
            ],
            assumptions=["Unit labels in metadata match the physical unit of the recorded data."],
            quality_flags=["units_consistent" if is_consistent else "unit_inconsistency_detected"]
            + (["unit_conversion_warning"] if warnings else [])
            + (["unit_unverified"] if unit_unverified else []),
            recommended_next_questions=[
                "Please confirm the physical unit and calibration for the flagged signal."
            ] if issues or warnings else [],
        )
        return SkillResult(output={"unit_conversion": conversions}, evidences=[evidence])
