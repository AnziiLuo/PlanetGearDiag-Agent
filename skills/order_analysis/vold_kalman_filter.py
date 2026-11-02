"""Vold-Kalman-style order component separation skill."""
from __future__ import annotations

from dsp.order_tracking import vold_kalman_filter_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal
from skills.order_analysis.tach_preprocessor import TachPreprocessorSkill


class VoldKalmanFilterSkill(BaseSkill):
    action_card = SkillActionCard(
        name="vold_kalman_filter",
        description="Separate a selected order component with smooth complex demodulation.",
        diagnostic_intents=["separate_order_component", "inspect_specific_order_energy"],
        evidence_targets=["order_component_separation"],
        required_inputs=["signal_selection"],
        outputs=["component_energy_ratio", "residual_energy_ratio", "target_order"],
        does_not_prove=["gear_fault", "fault_location", "fault_severity"],
        typical_failure_modes=["wrong_order_reference", "poor_speed_reference", "component_leakage"],
        recommended_followups=["computed_order_tracking", "order_envelope_spectrum", "residual_signal"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        tach = TachPreprocessorSkill().run(context, parameters).output
        summary = vold_kalman_filter_summary(
            data,
            tach["rpm_series"],
            signal.sampling_rate_hz,
            target_order=float(parameters.get("target_order", 1.0)),
            smooth_window_sec=float(parameters.get("smooth_window_sec", 0.2)),
        )
        summary["rpm_source"] = tach.get("source", "unknown")
        observed = {key: value for key, value in summary.items() if key not in {"component_signal", "residual_signal"}}
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Separate a selected order component")),
            observed,
        )
        artifacts = []
        if summary["component_signal"]:
            plot_count = min(len(summary["component_signal"]), 2048)
            artifacts.append(
                build_plot_artifact(
                    analysis,
                    "vold_kalman_order_component",
                    list(range(plot_count)),
                    summary["component_signal"][:plot_count],
                    "sample",
                    "amplitude",
                    "Separated Order Component",
                )
            )
        support = min(float(summary["component_energy_ratio"]), 0.8)
        if tach.get("source") == "nominal":
            support = min(support, 0.45)
        evidence = build_evidence(
            context,
            "order_component_separation",
            self.action_card.name,
            observed,
            "order_component_energy_separated" if summary["component_energy_ratio"] > 0.05 else "order_component_energy_weak",
            support,
            self.action_card.does_not_prove,
            [
                "This is a smooth demodulation approximation of Vold-Kalman filtering.",
                "Separated order energy can include normal operating components and leakage from neighboring orders.",
            ],
            ["Does the separated component correspond to a theory-derived order family?"],
        )
        return finalize_skill_result({"vold_kalman_filter": summary}, analysis, None, artifacts, [evidence])
