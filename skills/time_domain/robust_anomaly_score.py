"""Robust anomaly scoring without a known healthy baseline."""
from __future__ import annotations

from dsp.trend import robust_anomaly_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_plot_artifact, build_evidence, finalize_skill_result, load_selected_signal


class RobustAnomalyScoreSkill(BaseSkill):
    action_card = SkillActionCard(
        name="robust_anomaly_score",
        description="Score anomalous windows using MAD and Hampel-style robust statistics.",
        diagnostic_intents=["score_anomaly_without_baseline", "prioritize_windows"],
        evidence_targets=["robust_anomaly"],
        required_inputs=["signal_selection"],
        outputs=["robust_anomaly_score", "hampel_outlier_ratio", "top_anomalous_windows"],
        does_not_prove=["gear_fault", "fault_location", "fault_severity"],
        typical_failure_modes=["short_signal", "transient_operating_change", "heavy_tailed_normal_process"],
        recommended_followups=["change_point_detector", "spectral_kurtosis", "envelope_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        summary = robust_anomaly_summary(
            data,
            signal.sampling_rate_hz,
            window_sec=float(parameters.get("window_sec", 1.0)),
            stride_sec=float(parameters["stride_sec"]) if "stride_sec" in parameters else None,
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Score robust time-domain anomalies")),
            summary,
        )
        top_scores = [float(item["score"]) for item in summary["top_anomalous_windows"]]
        artifacts = []
        if top_scores:
            artifacts.append(
                build_plot_artifact(
                    analysis,
                    "robust_anomaly_top_scores",
                    list(range(len(top_scores))),
                    top_scores,
                    "rank",
                    "robust score",
                    "Top Robust Anomaly Scores",
                )
            )
        support = min(float(summary["robust_anomaly_score"]) / 8.0, 0.85)
        evidence = build_evidence(
            context,
            "robust_anomaly",
            self.action_card.name,
            summary,
            "robust_anomaly_windows_detected" if summary["robust_anomaly_score"] >= 3.0 else "robust_anomaly_score_low",
            support,
            self.action_card.does_not_prove,
            [
                "Robust anomaly scoring does not identify the physical source of impulses.",
                "Operating transients can produce high scores even when no fault is present.",
            ],
            ["Are anomalous windows periodic and aligned with a gear or bearing reference frequency?"],
        )
        return finalize_skill_result({"robust_anomaly": summary}, analysis, None, artifacts, [evidence])
