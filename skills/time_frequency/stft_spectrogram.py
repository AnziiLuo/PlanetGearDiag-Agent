from __future__ import annotations

from dsp.time_frequency import stft_energy_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_evidence,
    build_plot_artifact,
    finalize_skill_result,
    load_selected_signal,
)


class StftSpectrogramSkill(BaseSkill):
    action_card = SkillActionCard(
        name="stft_spectrogram",
        description="Summarize spectrogram energy drift for non-stationary vibration evidence.",
        diagnostic_intents=["inspect_time_frequency_variation", "assess_nonstationary_components"],
        evidence_targets=["time_frequency_variation"],
        required_inputs=["signal_selection"],
        outputs=["stft_energy_summary"],
        does_not_prove=["specific_fault_location", "fault_severity", "gear_fault"],
        typical_failure_modes=["short_signal", "window_resolution_tradeoff", "spectral_smearing"],
        recommended_followups=["order_spectrum", "order_envelope_spectrum", "cyclic_autocorrelation"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        summary = stft_energy_summary(
            data,
            signal.sampling_rate_hz,
            nperseg=int(parameters.get("nperseg", 256)),
            overlap=float(parameters.get("overlap", 0.5)),
            max_freq_hz=parameters.get("max_freq_hz"),
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Inspect time-frequency variation")),
            summary,
        )
        artifact = build_plot_artifact(
            analysis,
            "stft_energy",
            summary["time_preview"],
            summary["energy_preview"],
            "Time (s)",
            "Band energy",
            "STFT Energy Variation",
        )
        strength = min(0.8, 0.35 + float(summary["energy_variation"]) * 0.2)
        evidence = build_evidence(
            context,
            "time_frequency_variation",
            self.action_card.name,
            summary,
            "nonstationary_frequency_energy_observed",
            strength,
            self.action_card.does_not_prove,
            [
                "STFT resolution depends on window length and can smear short impulses.",
                "Time-frequency variation alone cannot localize a planetary gear component.",
            ],
            [
                "Should order tracking be used to reduce speed-smearing risk?",
                "Do sidebands persist across time windows?",
            ],
        )
        return finalize_skill_result({"stft_energy_summary": summary}, analysis, None, [artifact], [evidence])
