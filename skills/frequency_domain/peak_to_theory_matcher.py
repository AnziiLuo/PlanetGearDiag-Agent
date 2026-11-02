"""``peak_to_theory_matcher``：峰值与理论参考对齐。

立场：
- 把检测到的频谱 / 阶次域峰与 ``OrderReferenceBuilder`` 给出的理论参考对齐；
- 输出每个峰的 ``best_match`` 与 ``deviation_pct``；
- 用于把\"裸峰列表\"变成\"带语义的特征\"，便于 LLM 解读；
- evidence_type = ``peak_to_theory_match``；
- ``does_not_prove`` 必含 ``fault_location`` —— 即使匹配 GMF 也只是\"啮合相关\"；
- limitations：理论参考依赖 ``planetary_kinematics``，齿数 / 转速错误会导致大面积误匹配。
"""

from __future__ import annotations

from copy import deepcopy

from core.config import get_peak_detection_default
from dsp.peaks import detect_peaks_configured
from dsp.spectral import welch_psd
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    annotate_with_speed_refinement,
    build_analysis_result,
    build_evidence,
    build_peak_table,
    build_plot_artifact,
    finalize_skill_result,
    load_selected_signal,
    summarize_reference_matches,
)
from skills.frequency_domain._spectral_defaults import resolve_direct_welch_nperseg


class PeakToTheoryMatcherSkill(BaseSkill):
    action_card = SkillActionCard(
        name="peak_to_theory_matcher",
        description="Generate a peak table suitable for matching against theoretical references.",
        diagnostic_intents=["match_peaks_to_reference"],
        evidence_targets=["peak_theory_match"],
        required_inputs=["signal_selection"],
        outputs=["psd"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        reference = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
        if reference is None:
            raise ValueError("theoretical reference is required")

        nperseg, nperseg_source = resolve_direct_welch_nperseg(parameters, len(data))
        overlap = float(parameters.get("overlap", 0.5))
        tolerance_percent = float(parameters.get("tolerance_percent", 2.5))
        match_cfg = get_peak_detection_default("peak_to_theory_match")
        sideband_aware = bool(parameters.get("sideband_aware_matching", match_cfg.get("sideband_aware_matching", True)))
        sideband_guard_ratio = float(parameters.get("sideband_guard_ratio", match_cfg.get("sideband_guard_ratio", 0.45)))
        center_tolerance_percent = float(
            parameters.get("base_center_tolerance_percent", match_cfg.get("base_center_tolerance_percent", 0.5))
        )
        max_sideband_order = int(
            parameters.get("max_sideband_order_for_reference_labels", match_cfg.get("max_sideband_order_for_reference_labels", 3))
        )
        spectrum = welch_psd(
            data,
            signal.sampling_rate_hz,
            nperseg=nperseg,
            overlap=overlap,
            max_freq_hz=parameters.get("max_freq_hz"),
        )
        peak_result = detect_peaks_configured(
            spectrum.x_values,
            spectrum.y_values,
            self.action_card.name,
            domain="welch_psd",
            overrides=parameters,
        )
        raw_peaks = peak_result.display_peaks
        peak_info = peak_result.info.to_dict()

        matched_peaks = deepcopy(raw_peaks)
        frequency_resolution_hz = float(parameters.get("frequency_resolution_hz") or signal.sampling_rate_hz / max(nperseg, 1))
        min_sideband_spacing_hz = parameters.get("min_sideband_spacing_hz")
        if not isinstance(min_sideband_spacing_hz, (int, float)):
            sideband_values = [
                float(c.value_hz)
                for c in reference.sideband_candidates
                if c.value_hz and c.value_hz > 0
            ]
            min_sideband_spacing_hz = min(sideband_values) if sideband_values else None
        # B2/B3 (PoC改进建议): 间距集合默认扩到全部候选 (None → 全集), 并做两遍转速精修.
        # speed_refiner 写回的会话级 δ 作为初值, 匹配内仍可再修残差.
        initial_scale = parameters.get("refined_speed_scale")
        refine = annotate_with_speed_refinement(
            matched_peaks,
            reference,
            initial_speed_scale=float(initial_scale) if isinstance(initial_scale, (int, float)) else None,
            tolerance_percent=tolerance_percent,
            frequency_resolution_hz=frequency_resolution_hz,
            min_sideband_spacing_hz=float(min_sideband_spacing_hz) if isinstance(min_sideband_spacing_hz, (int, float)) else None,
            sideband_guard_ratio=sideband_guard_ratio,
            center_tolerance_percent=center_tolerance_percent,
            distinguish_gmf_sidebands=sideband_aware,
            max_sideband_order=max_sideband_order,
        )
        matched_count = refine["matched"]
        refined_speed_scale = refine.get("refined_speed_scale")
        match_summary = summarize_reference_matches(matched_peaks)
        match_tolerance_policy = {
            "base_tolerance_percent": tolerance_percent,
            "sideband_aware_matching": sideband_aware,
            "sideband_guard_ratio": sideband_guard_ratio,
            "base_center_tolerance_percent": center_tolerance_percent,
            "min_sideband_spacing_hz": float(min_sideband_spacing_hz) if isinstance(min_sideband_spacing_hz, (int, float)) else None,
            "frequency_resolution_hz": frequency_resolution_hz,
            "max_sideband_order_for_reference_labels": max_sideband_order,
            "sideband_reference_names": "all_candidates",
            "refined_speed_scale": refined_speed_scale,
        }

        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Match peaks to theoretical references")),
            {
                "nperseg": nperseg,
                "nperseg_source": nperseg_source,
                "overlap": overlap,
                "frequency_resolution_hz": frequency_resolution_hz,
                "matched_count": matched_count,
                "match_summary": match_summary,
                "match_tolerance_policy": match_tolerance_policy,
                "peak_detection": peak_info,
                # P7: reference_map 是 annotate_peaks_with_reference 的局部变量, 本作用域不存在
                # (历史重构遗留, 曾导致 NameError 必崩). 按真实参照集计数: GMF + 谐波 + sideband 候选,
                # 与 annotate 内部 reference_map 口径一致. 不能用 matched_count 代替.
                "reference_count": 1
                + len(reference.mesh_frequency.harmonics_hz)
                + len(reference.sideband_candidates),
            },
        )
        peak_table = build_peak_table(analysis, "hz", matched_peaks)
        # 绘图范围: 匹配内容集中在理论参照覆盖区 (≲数倍 GMF), 全 Nyquist 会把它压到左侧 ——
        # 截到最远匹配峰 ×1.25 (无匹配时退能量边界; 只裁绘图)。
        from dsp.artifacts import significant_x_max

        _matched_max_x = max(
            (float(p.x_value) for p in matched_peaks if p.matched_reference), default=0.0
        )
        _plot_x_max = _matched_max_x * 1.25 if _matched_max_x > 0 else significant_x_max(
            spectrum.x_values, spectrum.y_values
        )
        artifact = build_plot_artifact(
            analysis,
            "peak_theory_match",
            spectrum.x_values,
            spectrum.y_values,
            "Hz",
            "PSD",
            "Peak To Theory Match",
            x_max=_plot_x_max,
        )
        evidence = build_evidence(
            context,
            "peak_theory_match",
            self.action_card.name,
            {
                "matched_count": matched_count,
                "unique_reference_count": match_summary["unique_reference_count"],
                "grouped_matches": match_summary["grouped_matches"],
                "top_matches": [peak.model_dump() for peak in matched_peaks if peak.matched_reference][:10],
                "nperseg": nperseg,
                "nperseg_source": nperseg_source,
                "frequency_resolution_hz": frequency_resolution_hz,
                "match_tolerance_policy": match_tolerance_policy,
                "peak_detection": peak_info,
            },
            "peaks_align_with_theoretical_reference",
            0.7 if matched_count > 0 else 0.3,
            self.action_card.does_not_prove,
            ["Peak alignment alone does not establish a faulted member or severity."],
            ["Do matched peaks also exhibit expected sideband spacing or envelope repetition?"],
        )
        return finalize_skill_result(
            {"psd": spectrum.model_dump(mode="json")},
            analysis,
            peak_table,
            [artifact],
            [evidence],
        )
