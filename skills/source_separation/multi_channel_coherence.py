from __future__ import annotations

import numpy as np

from data.preprocessing.signal_reader import SignalReader
from dsp.source_separation import multi_channel_coherence_summary
from schemas.analysis_schema import SignalSelection
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_evidence,
    build_plot_artifact,
    finalize_skill_result,
)


class MultiChannelCoherenceSkill(BaseSkill):
    action_card = SkillActionCard(
        name="multi_channel_coherence",
        description="Estimate cross-channel coherence to distinguish shared vibration paths from local artifacts.",
        diagnostic_intents=["inspect_multi_channel_consistency", "screen_source_separation_need"],
        evidence_targets=["multi_channel_coherence"],
        required_inputs=["signal_selection"],
        outputs=["coherence_summary"],
        does_not_prove=["specific_fault_location", "fault_severity", "source_identity"],
        typical_failure_modes=["single_channel_signal", "sensor_phase_mismatch", "mounting_difference"],
        recommended_followups=["gmf_sideband_detector", "order_spectrum", "ica_bss"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        selection_raw = parameters.get("signal_selection")
        if not isinstance(selection_raw, dict):
            raise ValueError("signal_selection is required")
        selection = SignalSelection.model_validate(selection_raw)
        signal_repo = context.repositories["signal_repository"]
        signal = signal_repo.get(selection.signal_id)
        if signal is None:
            raise ValueError(f"signal not found: {selection.signal_id}")
        reader = SignalReader(context.repositories["object_store"])
        matrix = np.asarray(reader.read(signal.file_uri), dtype=float)
        summary = multi_channel_coherence_summary(
            matrix,
            signal.sampling_rate_hz,
            channel_a=int(parameters.get("channel_a", 0)),
            channel_b=int(parameters.get("channel_b", 1)),
            nperseg=int(parameters.get("nperseg", 512)),
            max_freq_hz=parameters.get("max_freq_hz"),
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Inspect multi-channel coherence")),
            summary,
        )
        artifact = build_plot_artifact(
            analysis,
            "multi_channel_coherence",
            summary["freq_preview"],
            summary["coherence_preview"],
            "Hz",
            "Coherence",
            "Multi-channel Coherence",
        )
        strength = min(0.85, max(0.35, float(summary["peak_coherence"])))
        evidence = build_evidence(
            context,
            "multi_channel_coherence",
            self.action_card.name,
            summary,
            "cross_channel_consistent_component_observed",
            strength,
            self.action_card.does_not_prove,
            [
                "High coherence can come from shared transfer paths, not only the fault source.",
                "Sensor placement and phase mismatch can bias coherence estimates.",
            ],
            [
                "Do coherent frequencies align with theoretical GMF or sideband families?",
                "Should source separation be used before component localization?",
            ],
        )
        return finalize_skill_result({"coherence_summary": summary}, analysis, None, [artifact], [evidence])
