"""Continuous wavelet time-frequency summary skill."""
from __future__ import annotations

from dsp.time_frequency import cwt_analysis_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class CwtAnalysisSkill(BaseSkill):
    action_card = SkillActionCard(
        name="cwt_analysis",
        description="Compute a compact Morlet-CWT energy and ridge summary.",
        diagnostic_intents=["inspect_transient_time_frequency_structure", "inspect_nonstationary_components"],
        evidence_targets=["cwt_time_frequency_energy"],
        required_inputs=["signal_selection"],
        outputs=["dominant_frequency_hz", "ridge_drift_hz", "band_energy_preview"],
        does_not_prove=["gear_fault", "fault_location", "fault_severity"],
        typical_failure_modes=["frequency_resolution_tradeoff", "edge_effects", "low_snr"],
        recommended_followups=["ridge_extraction", "time_frequency_peak_tracking", "order_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        summary = cwt_analysis_summary(
            data,
            signal.sampling_rate_hz,
            min_freq_hz=float(parameters.get("min_freq_hz", 1.0)),
            max_freq_hz=float(parameters["max_freq_hz"]) if "max_freq_hz" in parameters else None,
            frequency_bins=int(parameters.get("frequency_bins", 48)),
            wavelet_cycles=float(parameters.get("wavelet_cycles", 6.0)),
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute CWT time-frequency summary")),
            summary,
        )
        artifact = build_plot_artifact(
            analysis,
            "cwt_band_energy",
            summary.get("frequency_preview", []),
            summary.get("band_energy_preview", []),
            "Hz",
            "Mean CWT energy",
            "CWT Band Energy",
        )
        support = min(0.75, 0.3 + float(summary.get("max_energy", 0.0)) / (float(summary.get("max_energy", 0.0)) + 5.0))
        evidence = build_evidence(
            context,
            "cwt_time_frequency_energy",
            self.action_card.name,
            summary,
            "cwt_energy_structure_observed",
            support,
            self.action_card.does_not_prove,
            [
                "CWT frequency resolution depends on wavelet cycles and can smear close components.",
                "CWT energy concentration alone does not identify a planetary gear fault.",
            ],
            ["Does the CWT ridge match speed, GMF, or sideband theory over time?"],
        )
        return finalize_skill_result({"cwt_analysis": summary}, analysis, None, [artifact], [evidence])
