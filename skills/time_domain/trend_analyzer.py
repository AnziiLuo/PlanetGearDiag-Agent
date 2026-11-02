"""Analyze trends across ordered time-domain windows."""
from __future__ import annotations

from dsp.trend import trend_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, finalize_skill_result, load_selected_signal


class TrendAnalyzerSkill(BaseSkill):
    action_card = SkillActionCard(
        name="trend_analyzer",
        description="Analyze RMS, kurtosis, and crest-factor trends across ordered windows.",
        diagnostic_intents=["analyze_degradation_trend", "summarize_feature_trend"],
        evidence_targets=["feature_trend"],
        required_inputs=["signal_selection"],
        outputs=["rms_trend", "kurtosis_trend", "sideband_energy_trend", "alarm_trend"],
        does_not_prove=["gear_fault", "fault_location", "remaining_useful_life"],
        typical_failure_modes=["single_record_not_lifecycle_history", "operating_condition_drift", "short_signal"],
        recommended_followups=["baseline_compare", "change_point_detector", "gmf_sideband_detector"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        summary = trend_summary(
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
            str(parameters.get("diagnostic_question", "Analyze feature trends across windows")),
            summary,
        )
        trend_strength = abs(float(summary.get("rms_trend", {}).get("normalized_slope", 0.0))) if isinstance(summary.get("rms_trend"), dict) else 0.0
        support = min(trend_strength / 6.0, 0.8)
        evidence = build_evidence(
            context,
            "feature_trend",
            self.action_card.name,
            summary,
            "feature_trend_observed" if summary["alarm_trend"] != "stable_or_mixed" else "feature_trend_stable_or_mixed",
            support,
            self.action_card.does_not_prove,
            [
                "Single-record trends are not equivalent to fleet or lifecycle degradation history.",
                "Feature trends can be driven by operating-condition drift rather than damage progression.",
            ],
            ["Are trend changes consistent across frequency-domain and envelope-domain indicators?"],
        )
        return finalize_skill_result({"trend": summary}, analysis, None, [], [evidence])
