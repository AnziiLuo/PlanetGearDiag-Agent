"""Tacholess order tracking skill."""
from __future__ import annotations

from dsp.order_tracking import tacholess_order_tracking_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class TacholessOrderTrackingSkill(BaseSkill):
    action_card = SkillActionCard(
        name="tacholess_order_tracking",
        description="Estimate a speed curve from a dominant spectral ridge when no tachometer is available.",
        diagnostic_intents=["estimate_speed_without_tach", "prepare_order_tracking_without_keyphasor"],
        evidence_targets=["tacholess_speed_estimate"],
        required_inputs=["signal_selection"],
        outputs=["rpm_curve", "ridge_frequency_hz", "estimated_speed_confidence"],
        does_not_prove=["speed_truth", "gear_fault", "fault_location"],
        typical_failure_modes=["wrong_ridge_selected", "multiple_sources", "low_snr", "order_crossing"],
        recommended_followups=["computed_order_tracking", "order_spectrum", "tachometer_quality_check"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        summary = tacholess_order_tracking_summary(
            data,
            signal.sampling_rate_hz,
            min_hz=float(parameters.get("min_hz", 1.0)),
            max_hz=float(parameters["max_hz"]) if "max_hz" in parameters else None,
            reference_order=float(parameters.get("reference_order", 1.0)),
            window_sec=float(parameters.get("window_sec", 0.5)),
            overlap=float(parameters.get("overlap", 0.75)),
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Estimate tacholess speed ridge")),
            {key: value for key, value in summary.items() if key not in {"rpm_curve", "ridge_frequency_hz"}},
        )
        artifacts = []
        if summary["time_sec"] and summary["rpm_curve"]:
            artifacts.append(
                build_plot_artifact(
                    analysis,
                    "tacholess_rpm_curve",
                    summary["time_sec"],
                    summary["rpm_curve"],
                    "s",
                    "rpm",
                    "Tacholess Estimated RPM",
                )
            )
        confidence = float(summary["estimated_speed_confidence"])
        evidence = build_evidence(
            context,
            "tacholess_speed_estimate",
            self.action_card.name,
            {key: value for key, value in summary.items() if key not in {"rpm_curve", "ridge_frequency_hz"}},
            "tacholess_speed_estimate_available" if confidence >= 0.4 else "tacholess_speed_estimate_low_confidence",
            min(confidence, 0.75),
            self.action_card.does_not_prove,
            [
                "Tacholess tracking can lock onto the wrong ridge when multiple rotating sources are present.",
                "The estimated RPM curve is not a substitute for a verified tachometer or keyphasor.",
            ],
            ["Can tacholess speed be validated against metadata, sidebands, or a measured speed channel?"],
        )
        return finalize_skill_result({"tacholess_order_tracking": summary}, analysis, None, artifacts, [evidence])
