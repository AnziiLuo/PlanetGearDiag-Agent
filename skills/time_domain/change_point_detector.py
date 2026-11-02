"""Detect time-domain feature change-point candidates."""
from __future__ import annotations

from dsp.trend import change_point_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, finalize_skill_result, load_selected_signal


class ChangePointDetectorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="change_point_detector",
        description="Detect candidate operating-condition or fault-progression change points from windowed features.",
        diagnostic_intents=["detect_change_point", "separate_operating_regions"],
        evidence_targets=["change_point"],
        required_inputs=["signal_selection"],
        outputs=["change_detected", "change_point_time_sec", "change_score"],
        does_not_prove=["gear_fault", "fault_location", "fault_severity"],
        typical_failure_modes=["speed_change_misread_as_fault", "load_step", "insufficient_windows"],
        recommended_followups=["segment_quality_ranker", "trend_analyzer", "order_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        summary = change_point_summary(
            data,
            signal.sampling_rate_hz,
            window_sec=float(parameters.get("window_sec", 1.0)),
            stride_sec=float(parameters["stride_sec"]) if "stride_sec" in parameters else None,
            feature=str(parameters.get("feature", "rms")),
            min_windows_each_side=int(parameters.get("min_windows_each_side", 3)),
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Detect feature change-point candidates")),
            summary,
        )
        support = min(float(summary["change_score"]) / 8.0, 0.85)
        evidence = build_evidence(
            context,
            "change_point",
            self.action_card.name,
            summary,
            "change_point_candidate_observed" if summary["change_detected"] else "no_strong_change_point_observed",
            support,
            self.action_card.does_not_prove,
            [
                "A change point can be caused by load, speed, sensor contact, or acquisition changes.",
                "This detector uses mean-shift scoring and should be corroborated with operating metadata.",
            ],
            ["Should the signal be split into pre/post-change segments before spectral analysis?"],
        )
        return finalize_skill_result({"change_point": summary}, analysis, None, [], [evidence])
