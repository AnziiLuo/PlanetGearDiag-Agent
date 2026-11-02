from __future__ import annotations

import math

from typing import Any

from schemas.evidence_schema import EvidenceObject


def calibrate_fault_severity(evidences: list[EvidenceObject], *, top_hypothesis: str | None = None) -> dict[str, Any]:
    """Estimate fault severity from deterministic evidence.

    This is intentionally conservative: it provides an audit signal for reports,
    not a replacement for the diagnosis hypothesis score.
    """
    if top_hypothesis in {
        # E5 (PoC改进建议): carrier_modulation_only 移出 not_applicable —— 强 carrier 调制
        # 常与载荷不均/几何偏差并存 (ground truth 案例边带能量 11.5×GMF), 应有严重度。
        "load_fluctuation",
        "sensor_mount_looseness",
        "structural_resonance",
        "tach_or_speed_reference_error",
        "gear_config_input_error",
        "non_planetary_or_external_source",
    }:
        return {
            "severity": "not_applicable",
            "score": 0.0,
            "drivers": ["top hypothesis is not a confirmed damage mode"],
        }

    score = 0.0
    drivers: list[str] = []
    for ev in evidences:
        obs = ev.observed or {}
        if ev.evidence_type == "feature_trend":
            trend = str(obs.get("alarm_trend") or obs.get("trend") or "")
            if trend and trend not in {"stable", "stable_or_mixed", "none"}:
                score += 0.25
                drivers.append(f"feature_trend:{trend}")
        elif ev.evidence_type == "baseline_deviation":
            value = _first_number(obs, ("baseline_deviation_score", "deviation_score", "max_deviation"))
            if value is not None:
                if value >= 3.0:
                    score += 0.30
                    drivers.append(f"baseline_deviation high={value:.2f}")
                elif value >= 1.5:
                    score += 0.18
                    drivers.append(f"baseline_deviation medium={value:.2f}")
        elif ev.evidence_type == "gear_condition_indicator":
            value = _first_number(obs, ("condition_index", "gear_condition_index", "fm4", "na4", "crest_factor", "kurtosis"))
            if value is not None:
                if value >= 6.0:
                    score += 0.25
                    drivers.append(f"condition_indicator high={value:.2f}")
                elif value >= 3.5:
                    score += 0.12
                    drivers.append(f"condition_indicator medium={value:.2f}")
        elif ev.evidence_type == "gmf_sideband_pattern":
            # E5: 调制深度维度 —— 边带能量比是单记录 session 里最可用的幅值型严重度信号
            # (此前只认 trend/baseline, 单记录必然 unknown)。
            ratio = _first_number(obs, ("sideband_energy_ratio",))
            if ratio is not None:
                if ratio >= 5.0:
                    score += 0.25
                    drivers.append(f"sideband_energy_ratio high={ratio:.2f}")
                elif ratio >= 2.0:
                    score += 0.15
                    drivers.append(f"sideband_energy_ratio medium={ratio:.2f}")
        elif ev.evidence_type == "phasing_rule_violation":
            ratio = _first_number(obs, ("violation_energy_ratio",))
            if ratio is not None and ratio >= 0.3:
                score += 0.20
                drivers.append(f"phasing_rule_violation ratio={ratio:.2f}")
        elif ev.evidence_type in {"envelope_periodic_impulse", "squared_envelope_periodic_impulse"}:
            peaks = obs.get("top_peaks") or []
            matched = int(obs.get("matched_reference_count") or 0)
            if peaks and matched > 0:
                score += 0.15
                drivers.append("matched envelope peaks")
            # E5: 包络族幅值相对谱底的 dB 分档 —— 第二个幅值型严重度信号
            # (族成员进 family_summary 的门槛是 5×floor≈14dB, 这里只给显著超出者加分)。
            best_db = None
            for fam in obs.get("family_summary") or []:
                if not isinstance(fam, dict):
                    continue
                floor = fam.get("amplitude_floor")
                amplitudes = fam.get("amplitudes") or []
                if not (isinstance(floor, (int, float)) and floor > 0 and amplitudes):
                    continue
                try:
                    ratio = max(float(a) for a in amplitudes) / float(floor)
                except (TypeError, ValueError):
                    continue
                if ratio > 0:
                    db = 20.0 * math.log10(ratio)
                    best_db = db if best_db is None else max(best_db, db)
            if best_db is not None:
                if best_db >= 30.0:
                    score += 0.20
                    drivers.append(f"envelope_family_amplitude {best_db:.1f} dB above floor (high)")
                elif best_db >= 20.0:
                    score += 0.10
                    drivers.append(f"envelope_family_amplitude {best_db:.1f} dB above floor (medium)")
        elif ev.evidence_type in {"tsa_residual_indicator", "tsa_residual_signal"}:
            score += 0.12 * max(0.2, min(float(ev.confidence_hint or 0.0), 1.0))
            drivers.append("TSA residual evidence")

    score = max(0.0, min(score, 1.0))
    if score >= 0.65:
        severity = "severe"
    elif score >= 0.35:
        severity = "moderate"
    elif score >= 0.12:
        severity = "early"
    else:
        severity = "unknown"
    # A5 (PoC改进建议): 单位未验证 (±126 标 "g" 还是 "m/s²" 语义完全不同) 时
    # severity 降一级 —— 幅值型判据在未知标定下不可信。
    unit_unverified = any(
        (ev.observed or {}).get("unit_unverified") or "unit_unverified" in (ev.quality_flags or [])
        for ev in evidences
    )
    if unit_unverified and severity in {"severe", "moderate", "early"}:
        downgrade = {"severe": "moderate", "moderate": "early", "early": "unknown"}
        severity = downgrade[severity]
        drivers.append("unit_unverified: signal unit not recognized; severity downgraded one level")
    return {"severity": severity, "score": round(score, 4), "drivers": drivers[:6]}


def _first_number(payload: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    return None
