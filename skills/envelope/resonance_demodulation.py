"""Resonance-band demodulation skill."""
from __future__ import annotations

import math

from dsp.envelope_enhancement import resonance_demodulation_summary
from schemas.peak_schema import PeakItem
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import annotate_peaks_with_reference, build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class ResonanceDemodulationSkill(BaseSkill):
    action_card = SkillActionCard(
        name="resonance_demodulation",
        description="Demodulate a candidate resonance band and summarize envelope modulation peaks.",
        diagnostic_intents=["inspect_resonance_demodulation", "inspect_periodic_impulses"],
        evidence_targets=["resonance_demodulation"],
        required_inputs=["signal_selection"],
        outputs=["selected_band", "dominant_modulation_hz", "top_peaks"],
        does_not_prove=["gear_fault", "fault_location", "fault_severity"],
        typical_failure_modes=["poor_band_selection", "structural_resonance_not_damage", "variable_speed_smearing"],
        recommended_followups=["peak_to_theory_matcher", "order_envelope_spectrum", "cyclic_frequency_matcher"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        low_hz = parameters.get("low_hz")
        high_hz = parameters.get("high_hz")
        summary = resonance_demodulation_summary(
            data,
            signal.sampling_rate_hz,
            low_hz=float(low_hz) if low_hz is not None else None,
            high_hz=float(high_hz) if high_hz is not None else None,
            nperseg=int(parameters.get("nperseg", 1024)),
            min_modulation_hz=float(parameters.get("min_modulation_hz", 1.0)),
            max_modulation_hz=float(parameters["max_modulation_hz"]) if "max_modulation_hz" in parameters else None,
        )
        spectrum = summary["spectrum"]
        observed = {key: value for key, value in summary.items() if key != "spectrum"}
        # B2 (R5): 把 resonance 解调峰对理论参照做就地匹配, 让成员峰 (sun_relative_to_carrier 等)
        # 对确定性打分可见 —— 此前 observed 不含 matched_reference, 6/23 的 resonance 互证只有 LLM 能用.
        # top_peaks 底层是 dict(键 frequency_hz/amplitude/prominence), 与 PeakItem.x_value 键名不同,
        # 故先归一化成 PeakItem 再调通用注解器, 最后写回 model_dump (与 envelope_spectrum 的 observed 同构).
        raw_peaks = observed.get("top_peaks") or []
        peak_items = [
            PeakItem(
                x_value=float(p.get("frequency_hz", 0.0)),
                amplitude=float(p.get("amplitude", 0.0)),
                prominence=float(p.get("prominence", 0.0)),
                source_skill=self.action_card.name,
            )
            for p in raw_peaks
            if isinstance(p, dict)
        ]
        matched_reference_count = 0
        try:
            reference = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
            annotate_peaks_with_reference(peak_items, reference)
            matched_reference_count = sum(1 for p in peak_items[:10] if p.matched_reference)
        except Exception:
            matched_reference_count = 0
        observed["top_peaks"] = [p.model_dump() for p in peak_items]
        observed["matched_reference_count"] = matched_reference_count
        # B2: resonance 带本身是共振解调带, band_role=resonance 让 hypothesis_agent 的成员定位门槛
        # (须 band_role∈{gmf_modulation_band, resonance}) 与覆盖判定能识别它.
        observed["band_role"] = "resonance"
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Demodulate resonance band")),
            observed,
        )
        # 绘图范围: 解调谱内容集中低频, 按能量边界截, 保证全部 top 峰可见 (同 envelope_spectrum)。
        from dsp.artifacts import significant_x_max

        plot_x_max = significant_x_max(spectrum["x_values"], spectrum["y_values"])
        kept_max_x = max((p.x_value for p in peak_items), default=0.0)
        if plot_x_max is not None and kept_max_x > 0:
            plot_x_max = max(plot_x_max, kept_max_x * 1.3)
        artifact = build_plot_artifact(
            analysis,
            "resonance_demodulation_spectrum",
            spectrum["x_values"],
            spectrum["y_values"],
            "Hz",
            "Amplitude",
            "Resonance Demodulation Spectrum",
            x_max=plot_x_max,
        )
        support = min(math.log1p(float(observed["peak_to_median_ratio"])) / 4.0, 0.82)
        evidence = build_evidence(
            context,
            "resonance_demodulation",
            self.action_card.name,
            observed,
            "resonance_modulation_observed" if observed["dominant_modulation_hz"] else "resonance_modulation_not_resolved",
            support,
            self.action_card.does_not_prove,
            [
                "Resonance demodulation depends strongly on the selected band.",
                "A modulation peak can reflect structural resonance or transfer-path amplification rather than damage.",
            ],
            ["Does the dominant modulation match gear, carrier, or bearing theory within tolerance?"],
        )
        return finalize_skill_result({"resonance_demodulation": summary}, analysis, None, [artifact], [evidence])
