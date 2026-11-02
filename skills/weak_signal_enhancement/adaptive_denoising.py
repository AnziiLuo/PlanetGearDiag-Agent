from __future__ import annotations

from dsp.weak_signal import adaptive_denoising_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_evidence,
    build_plot_artifact,
    finalize_skill_result,
    load_selected_signal,
)


class AdaptiveDenoisingSkill(BaseSkill):
    action_card = SkillActionCard(
        name="adaptive_denoising",
        description="Run conservative denoising and report enhancement risk before weak-signal interpretation.",
        diagnostic_intents=["prepare_weak_signal_enhancement", "assess_denoising_candidate"],
        evidence_targets=["denoising_candidate"],
        required_inputs=["signal_selection"],
        outputs=["denoising_summary"],
        does_not_prove=["gear_fault", "specific_fault_location", "fault_severity"],
        typical_failure_modes=["over_smoothing", "impulse_removal", "parameter_sensitivity"],
        recommended_followups=["envelope_spectrum", "cyclic_autocorrelation", "critic_review"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        summary = adaptive_denoising_summary(
            data,
            method=str(parameters.get("method", "wiener")),
            kernel_size=int(parameters.get("kernel_size", 9)),
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Assess adaptive denoising candidate")),
            summary,
        )
        artifact = build_plot_artifact(
            analysis,
            "adaptive_denoising_residual",
            list(range(len(summary["residual_preview"]))),
            summary["residual_preview"],
            "Sample",
            "Residual",
            "Adaptive Denoising Residual",
        )
        strength = min(0.7, max(0.3, float(summary["snr_proxy"]) / 20.0))
        evidence = build_evidence(
            context,
            "denoising_candidate",
            self.action_card.name,
            summary,
            "weak_signal_enhancement_candidate_available",
            strength,
            self.action_card.does_not_prove,
            [
                "Denoising may remove true impulsive fault content.",
                "Enhanced signals must be re-validated against raw-signal evidence.",
            ],
            [
                "Does the same fault-related peak exist before denoising?",
                "Should Critic review the enhancement parameters before using this as evidence?",
            ],
        )
        return finalize_skill_result({"denoising_summary": summary}, analysis, None, [artifact], [evidence])
