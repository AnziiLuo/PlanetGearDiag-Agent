"""Compare current time-domain features with a baseline."""
from __future__ import annotations

from dsp.trend import baseline_compare_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, finalize_skill_result, load_selected_signal


class BaselineCompareSkill(BaseSkill):
    action_card = SkillActionCard(
        name="baseline_compare",
        description="Compare current features against a healthy baseline or an in-record reference segment.",
        diagnostic_intents=["compare_with_baseline", "detect_feature_deviation"],
        evidence_targets=["baseline_deviation"],
        required_inputs=["signal_selection"],
        outputs=["baseline_deviation_score", "changed_features", "abnormality_confidence"],
        does_not_prove=["gear_fault", "fault_location", "fault_severity"],
        typical_failure_modes=["baseline_not_healthy", "operating_condition_mismatch", "within_record_reference_not_historical"],
        recommended_followups=["trend_analyzer", "change_point_detector", "envelope_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        baseline_raw = parameters.get("baseline_features")
        baseline_features = baseline_raw if isinstance(baseline_raw, dict) else None
        summary = baseline_compare_summary(
            data,
            signal.sampling_rate_hz,
            baseline_features=baseline_features,
            baseline_fraction=float(parameters.get("baseline_fraction", 0.3)),
            relative_tolerance=float(parameters.get("relative_tolerance", 0.2)),
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compare current signal with baseline features")),
            summary,
        )
        support = min(float(summary["abnormality_confidence"]), 0.9)
        evidence = build_evidence(
            context,
            "baseline_deviation",
            self.action_card.name,
            summary,
            "baseline_deviation_observed" if summary["changed_features"] else "baseline_similarity_observed",
            support,
            self.action_card.does_not_prove,
            [
                "Baseline deviation is only meaningful when operating conditions and sensor configuration are comparable.",
                "An in-record reference segment is not a verified healthy baseline.",
            ],
            ["Do frequency-domain or envelope-domain features show a physically plausible fault pattern?"],
        )
        return finalize_skill_result({"baseline_compare": summary}, analysis, None, [], [evidence])
