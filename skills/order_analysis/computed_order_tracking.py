"""Computed order tracking skill using a known speed reference."""
from __future__ import annotations

from dsp.order_tracking import computed_order_tracking_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal
from skills.order_analysis.tach_preprocessor import TachPreprocessorSkill


class ComputedOrderTrackingSkill(BaseSkill):
    action_card = SkillActionCard(
        name="computed_order_tracking",
        description="Track amplitudes of selected orders using a tachometer or nominal speed reference.",
        diagnostic_intents=["track_order_amplitudes", "inspect_variable_speed_order_behavior"],
        evidence_targets=["computed_order_tracking"],
        required_inputs=["signal_selection"],
        outputs=["order_tracks", "order_statistics", "tracking_quality"],
        does_not_prove=["gear_fault", "fault_location", "fault_severity"],
        typical_failure_modes=["poor_speed_reference", "rapid_speed_transient", "order_crossing"],
        recommended_followups=["order_spectrum", "vold_kalman_filter", "order_envelope_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        tach = TachPreprocessorSkill().run(context, parameters).output
        target_orders_raw = parameters.get("target_orders", [1.0])
        target_orders = [float(item) for item in target_orders_raw] if isinstance(target_orders_raw, list) else [float(target_orders_raw)]
        summary = computed_order_tracking_summary(
            data,
            tach["rpm_series"],
            signal.sampling_rate_hz,
            target_orders=target_orders,
            window_sec=float(parameters.get("window_sec", 0.5)),
            overlap=float(parameters.get("overlap", 0.5)),
        )
        summary["rpm_source"] = tach.get("source", "unknown")
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Track selected order amplitudes")),
            {key: value for key, value in summary.items() if key != "order_tracks"},
        )
        artifacts = []
        if summary["time_sec"] and summary["order_tracks"]:
            first_order = next(iter(summary["order_tracks"]))
            artifacts.append(
                build_plot_artifact(
                    analysis,
                    "computed_order_tracking",
                    summary["time_sec"],
                    summary["order_tracks"][first_order],
                    "s",
                    "amplitude",
                    f"Computed Order Tracking {first_order}x",
                )
            )
        support = 0.75 if summary["tracking_quality"] in {"stable_speed", "variable_speed_tracked"} else 0.35
        if tach.get("source") == "nominal":
            support = min(support, 0.5)
        evidence = build_evidence(
            context,
            "computed_order_tracking",
            self.action_card.name,
            {key: value for key, value in summary.items() if key != "order_tracks"},
            "order_amplitude_tracks_available",
            support,
            self.action_card.does_not_prove,
            [
                "Computed order tracking quality depends on speed-reference accuracy.",
                "Tracked order amplitudes require theory matching before component-level interpretation.",
            ],
            ["Are tracked order ridges consistent with order spectrum peaks and theoretical references?"],
        )
        return finalize_skill_result({"computed_order_tracking": summary}, analysis, None, artifacts, [evidence])
