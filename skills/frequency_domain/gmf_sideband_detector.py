"""skill ``gmf_sideband_detector``：GMF 边带检测。

立场：
- 在 GMF 附近 ±N 个候选间距内寻找边带；
- 候选间距由阶段 2 ``SidebandCandidateGenerator`` 提供（fc, fp, fs 等）；
- 输出 ``sideband_pairs`` 与 ``combined_score``；
- evidence_type = ``gmf_sideband_pattern``；调用 ``build_sideband_evidence``；
- ``does_not_prove`` 必含 ``specific_planet_gear_fault`` / ``sun_gear_fault`` /
  ``ring_gear_fault`` —— 边带组合需要其他证据交叉验证；
- ``support_strength`` ∈ [0.4, 0.75]：根据 combined_score 决定。
"""

from __future__ import annotations

from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository
from dsp.peaks import detect_peaks_configured
from dsp.sidebands import detect_sidebands
from dsp.spectral import welch_psd
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_peak_table, build_plot_artifact, finalize_skill_result, load_selected_signal
from skills.frequency_domain._spectral_defaults import resolve_direct_welch_nperseg


def _assess_resolution_quality(resolution_hz: float | None, min_spacing_hz: float | None) -> str:
    if resolution_hz is None or min_spacing_hz is None or min_spacing_hz <= 0:
        return "unknown"
    ratio = resolution_hz / min_spacing_hz
    if ratio <= 1.0 / 8.0:
        return "good"
    if ratio <= 1.0 / 5.0:
        return "acceptable"
    if ratio <= 1.0 / 3.0:
        return "coarse"
    return "insufficient"


def _score_sideband_pattern(
    row: dict[str, object],
    *,
    min_prominence: float,
    resolution_hz: float,
    min_spacing_hz: float,
) -> tuple[float, list[str], str]:
    warnings: list[str] = []
    symmetry = float(row.get("symmetry_score") or 0.0)
    ser = float(row.get("sideband_energy_ratio") or 0.0)
    center_matched = bool(row.get("center_matched"))
    score = symmetry

    if ser <= 0.0:
        score *= 0.35
        warnings.append("sideband_energy_ratio is zero; sideband evidence is downgraded")
    elif ser < 0.05:
        score *= 0.6
        warnings.append("sideband_energy_ratio is weak; sideband evidence is downgraded")

    if not center_matched:
        score *= 0.5
        warnings.append("center GMF peak was not matched; sideband evidence is downgraded")

    if min_prominence <= 0:
        score *= 0.7
        warnings.append("min_prominence is zero; sideband count may include weak local maxima")

    quality = _assess_resolution_quality(resolution_hz, min_spacing_hz)
    if quality == "coarse":
        score *= 0.6
        warnings.append(
            f"frequency resolution {resolution_hz:.3f} Hz is coarse for min sideband spacing {min_spacing_hz:.3f} Hz"
        )
    elif quality == "insufficient":
        score *= 0.4
        warnings.append(
            f"frequency resolution {resolution_hz:.3f} Hz is insufficient for min sideband spacing {min_spacing_hz:.3f} Hz"
        )

    score = max(0.0, min(score, 1.0))
    if score < 0.25:
        evidence_quality = "weak"
    elif score < 0.5:
        evidence_quality = "candidate"
    elif score < 0.75:
        evidence_quality = "moderate"
    else:
        evidence_quality = "strong"
    return score, warnings, evidence_quality


def _strongest_gmf_family_peak(observed: dict[str, object]) -> dict[str, object]:
    """Return the strongest center/sideband peak in the selected GMF family."""
    center_amp = float(observed.get("center_amplitude") or 0.0)
    center_hz = observed.get("center_peak_hz")
    best: dict[str, object] = {
        "role": "center",
        "target_hz": observed.get("center_hz"),
        "matched_peak_hz": center_hz,
        "amplitude": center_amp,
        "sideband_order": 0,
        "side": "center",
    }
    for item in observed.get("matched_sidebands") or []:
        if not isinstance(item, dict):
            continue
        try:
            amp = float(item.get("amplitude") or 0.0)
        except (TypeError, ValueError):
            continue
        if amp > float(best.get("amplitude") or 0.0):
            order = item.get("order")
            side = item.get("side")
            best = {
                "role": f"{side}_sideband_order_{order}",
                "target_hz": item.get("target_hz"),
                "matched_peak_hz": item.get("matched_peak_hz"),
                "amplitude": amp,
                "sideband_order": order,
                "side": side,
            }
    return best


class GmfSidebandDetectorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="gmf_sideband_detector",
        description="Detect GMF-centered sideband patterns using theoretical references.",
        diagnostic_intents=["inspect_gmf_sidebands"],
        evidence_targets=["gmf_sideband_pattern"],
        required_inputs=["signal_selection"],
        outputs=["sideband_pattern"],
        does_not_prove=["specific_planet_gear_fault", "sun_gear_fault", "ring_gear_fault", "fault_severity"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        reference = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
        if reference is None:
            raise ValueError("theoretical reference is required")
        # 修法三.3 (固定覆盖链问题分析 §5.3): 直调路径元数据自馈 —— skill 自己已从 reference
        # 拿到全部候选间距, 若调用方未传 nperseg/min_sideband_spacing_hz, 用最小间距 (排除
        # hunting_tooth) 喂给 I5 的分辨率推断, 避免落回 1024 默认 (19.5Hz@20kHz, 边带全糊)。
        # PoC 模式 ParameterResolver 已填这些键, 不受影响; 修的是 skill_cli 直调会踩的坑。
        if "nperseg" not in parameters and "min_sideband_spacing_hz" not in parameters:
            spacing_values = [
                float(c.value_hz)
                for c in reference.sideband_candidates
                if c.value_hz and c.value_hz > 0.0 and c.name != "hunting_tooth_frequency"
            ]
            if spacing_values:
                parameters = dict(parameters)
                parameters["min_sideband_spacing_hz"] = min(spacing_values)
                parameters["sampling_rate_hz"] = float(signal.sampling_rate_hz)
        nperseg, nperseg_source = resolve_direct_welch_nperseg(parameters, len(data))
        spectrum = welch_psd(data, signal.sampling_rate_hz, nperseg=nperseg, overlap=float(parameters.get("overlap", 0.5)), max_freq_hz=parameters.get("max_freq_hz"))
        peak_result = detect_peaks_configured(
            spectrum.x_values,
            spectrum.y_values,
            self.action_card.name,
            domain="welch_psd",
            overrides=parameters,
        )
        peaks_for_sidebands = peak_result.filtered_peaks
        peaks_for_table = peak_result.display_peaks
        peak_info = peak_result.info.to_dict()
        gmf_hz = float(reference.mesh_frequency.value_hz)
        tolerance_percent = float(parameters.get("tolerance_percent", 2.0))
        max_order = int(parameters.get("max_sideband_order", 5))
        # 候选间距集: 取所有 value_hz>0 的 sideband_candidate (运动学 + 故障 LFCF)。
        # B1: 猎齿频率是低频"装配重复接触"指纹, 不是 GMF 边带间距 —— ~0.4Hz 的间距
        # 在分辨率量级上必然"命中"大量伪边带 (自动放宽容差后更甚), 会抢占 best_spacing。
        candidates = [
            c
            for c in reference.sideband_candidates
            if c.value_hz and c.value_hz > 0.0 and c.name != "hunting_tooth_frequency"
        ]
        # 用户显式指定 candidate_spacing_name 时只测该间距 (定向查询), 否则全间距扫描择优。
        explicit = parameters.get("candidate_spacing_name")
        if explicit:
            picked = [c for c in candidates if c.name == str(explicit)]
            candidates = picked or candidates
        if not candidates:
            raise ValueError("no sideband candidates available")
        min_candidate_spacing_hz = min(float(c.value_hz) for c in candidates if c.value_hz and c.value_hz > 0.0)
        frequency_resolution_hz = float(parameters.get("frequency_resolution_hz") or signal.sampling_rate_hz / max(nperseg, 1))
        frequency_resolution_quality = str(
            parameters.get("frequency_resolution_quality")
            or _assess_resolution_quality(frequency_resolution_hz, min_candidate_spacing_hz)
        )
        parameter_warnings = list(parameters.get("parameter_warnings") or [])
        min_prominence = float(peak_info.get("min_prominence") or 0.0)

        _rel_rank = {"high": 3, "medium": 2, "low": 1, "insufficient": 0}

        def _scan_center(center_hz: float) -> list[dict]:
            rows = []
            for cand in candidates:
                res = detect_sidebands(peaks_for_sidebands, center_hz, cand.value_hz, tolerance_percent, max_order)
                raw_score = float(res.get("combined_score") or 0.0)
                score, row_warnings, row_quality = _score_sideband_pattern(
                    res,
                    min_prominence=min_prominence,
                    resolution_hz=frequency_resolution_hz,
                    min_spacing_hz=min_candidate_spacing_hz,
                )
                res["raw_symmetry_score"] = raw_score
                res["combined_score"] = score
                res["warnings"] = row_warnings
                res["evidence_quality"] = row_quality
                rows.append(
                    {
                        "spacing_name": cand.name,
                        "spacing_hz": cand.value_hz,
                        "reliability": cand.reliability,
                        **res,
                    }
                )
            return rows

        def _best_row(rows: list[dict]) -> dict:
            return max(
                rows,
                key=lambda r: (r["combined_score"], r["sideband_count"], _rel_rank.get(r["reliability"], 0)),
            )

        # B4 (PoC改进建议): 多中心扫描 —— 故障边带主要住在高阶 GMF 区 (600rpm 数据 1×GMF
        # 附近几乎空, 5×/7×GMF 区是它的 40/800 倍), 单扫 GMF 基频等于没看主战场。
        spectrum_max_hz = float(spectrum.x_values[-1]) if spectrum.x_values else gmf_hz
        max_centers = int(parameters.get("max_centers", 12))
        l_max = max(1, min(max_centers, int(spectrum_max_hz / gmf_hz)))
        per_center = []
        for l in range(1, l_max + 1):
            center_hz_l = gmf_hz * l
            if center_hz_l + min_candidate_spacing_hz > spectrum_max_hz:
                break
            rows = _scan_center(center_hz_l)
            best_row = _best_row(rows)
            per_center.append(
                {
                    "center_name": "GMF" if l == 1 else f"GMF_{l}x",
                    "center_l": l,
                    "center_hz": center_hz_l,
                    "best_spacing_name": best_row["spacing_name"],
                    "best_combined_score": best_row["combined_score"],
                    "best_sideband_energy_ratio": best_row.get("sideband_energy_ratio"),
                    "best_sideband_count": best_row["sideband_count"],
                    "rows": rows,
                }
            )
        if not per_center:
            per_center = [
                {
                    "center_name": "GMF",
                    "center_l": 1,
                    "center_hz": gmf_hz,
                    "rows": _scan_center(gmf_hz),
                }
            ]
        # 主结果 = 边带能量占比最高的中心 (次选 combined_score)。
        chosen_center = max(
            per_center,
            key=lambda c: (
                float(c.get("best_sideband_energy_ratio") or 0.0),
                float(c.get("best_combined_score") or 0.0),
            ),
        )
        center_hz = chosen_center["center_hz"]
        per_spacing = chosen_center["rows"]
        best = _best_row(per_spacing)
        warnings = [*parameter_warnings, *list(best.get("warnings") or [])]
        observed = {
            "center_name": chosen_center["center_name"],
            "center_hz": center_hz,
            "scanned_center_count": len(per_center),
            "per_center": [
                {k: v for k, v in c.items() if k != "rows"} for c in per_center
            ],
            "best_spacing_name": best["spacing_name"],
            "best_spacing_hz": best["spacing_hz"],
            "best_spacing_reliability": best["reliability"],
            "nperseg": nperseg,
            "nperseg_source": nperseg_source,
            "frequency_resolution_hz": frequency_resolution_hz,
            "target_frequency_resolution_hz": parameters.get("target_frequency_resolution_hz"),
            "min_sideband_spacing_hz": parameters.get("min_sideband_spacing_hz") or min_candidate_spacing_hz,
            "min_candidate_spacing_hz": min_candidate_spacing_hz,
            "resolution_ratio_to_min_spacing": parameters.get("resolution_ratio_to_min_spacing"),
            "frequency_resolution_quality": frequency_resolution_quality,
            "parameter_warnings": parameter_warnings,
            "peak_detection": peak_info,
            "scanned_spacing_count": len(per_spacing),
            "per_spacing": per_spacing,
            "sideband_count": best["sideband_count"],
            "symmetry_score": best["symmetry_score"],
            "raw_symmetry_score": best.get("raw_symmetry_score"),
            "combined_score": best["combined_score"],
            "asymmetry_score": best.get("asymmetry_score"),
            "sideband_energy_ratio": best.get("sideband_energy_ratio"),
            "center_matched": best.get("center_matched"),
            "center_peak_hz": best.get("center_peak_hz"),
            "center_amplitude": best.get("center_amplitude"),
            "matched_sidebands": best.get("matched_sidebands") or [],
            "evidence_quality": best.get("evidence_quality"),
            "warnings": warnings,
        }
        observed["strongest_near_gmf"] = _strongest_gmf_family_peak(observed)
        analysis = build_analysis_result(context, signal, selection, self.action_card.name, str(parameters.get("diagnostic_question", "Detect GMF sidebands")), observed)
        peak_table = build_peak_table(analysis, "hz", peaks_for_table)
        # 绘图范围: 边带内容住在已扫描的 l×GMF 中心族内, 全 Nyquist 会把它压到左侧 ——
        # 截到最后一个扫描中心 + 30×最大候选间距 (只裁绘图, 检测逻辑不动)。
        _max_spacing = max((c.value_hz for c in candidates if c.value_hz > 0), default=0.0)
        _plot_x_max = (
            float(per_center[-1]["center_hz"]) + 30.0 * _max_spacing
            if per_center and _max_spacing > 0
            else None
        )
        artifact = build_plot_artifact(
            analysis, "gmf_sidebands", spectrum.x_values, spectrum.y_values, "Hz", "PSD",
            "GMF Sideband Pattern", x_max=_plot_x_max,
        )
        support_strength = min(0.75, max(0.2, float(observed["combined_score"])))
        if not observed["center_matched"] or float(observed.get("sideband_energy_ratio") or 0.0) <= 0.0:
            support_strength = min(support_strength, 0.35)
        if frequency_resolution_quality in {"coarse", "insufficient"}:
            support_strength = min(support_strength, 0.4)
        evidence = build_evidence(
            context,
            "gmf_sideband_pattern",
            self.action_card.name,
            observed,
            "mesh_related_modulation_observed",
            support_strength,
            self.action_card.does_not_prove,
            [
                "GMF sidebands may arise from normal planetary transfer-path modulation or load variation.",
                "Component localization requires additional evidence.",
            ],
            [
                "Does cepstrum analysis confirm repeated sideband spacing?",
                "Does the same spacing persist in order-domain analysis?",
            ],
        )
        return finalize_skill_result({"sideband_pattern": observed}, analysis, peak_table, [artifact], [evidence])
