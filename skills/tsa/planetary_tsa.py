"""Planetary gearbox specific TSA skill."""
from __future__ import annotations

from dsp.order_tracking import planetary_tsa_summary
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class PlanetaryTsaSkill(BaseSkill):
    action_card = SkillActionCard(
        name="planetary_tsa",
        description="Compute planet-phase synchronous averages when planetary context is available.",
        diagnostic_intents=["inspect_planet_synchronous_structure", "compare_planet_phase_signatures"],
        evidence_targets=["planetary_tsa_evidence"],
        required_inputs=["signal_selection"],
        outputs=["planet_rms", "repeatability_score", "planet_phase_offsets_samples"],
        does_not_prove=["planet_gear_fault", "fault_location", "fault_severity"],
        typical_failure_modes=["missing_planet_phase", "wrong_samples_per_cycle", "sensor_position_unknown"],
        recommended_followups=["residual_signal", "tsa_indicator_extractor", "order_envelope_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        planet_count = parameters.get("planet_count")
        if planet_count is None:
            asset = context.repositories["asset_repository"].get(context.asset_id)
            gear_config = getattr(asset, "gear_config", None)
            planet_count = getattr(gear_config, "planet_count", None) if gear_config is not None else None
        offsets_raw = parameters.get("phase_offsets_samples")
        phase_offsets = [int(item) for item in offsets_raw] if isinstance(offsets_raw, list) else None
        summary = planetary_tsa_summary(
            data,
            samples_per_cycle=int(parameters["samples_per_cycle"]) if "samples_per_cycle" in parameters else None,
            planet_count=int(planet_count) if planet_count else None,
            phase_offsets_samples=phase_offsets,
        )
        observed = {key: value for key, value in summary.items() if key != "planet_averages"}
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute planetary TSA")),
            observed,
        )
        artifacts = []
        if summary["status"] == "computed" and summary["planet_averages"]:
            first_average = summary["planet_averages"][0]
            artifacts.append(
                build_plot_artifact(
                    analysis,
                    "planetary_tsa_first_planet",
                    list(range(len(first_average))),
                    first_average,
                    "sample",
                    "amplitude",
                    "Planetary TSA First Phase",
                )
            )
        support = 0.72 if summary["status"] == "computed" and float(summary["repeatability_score"]) > 0.2 else 0.15
        evidence = build_evidence(
            context,
            "planetary_tsa_evidence",
            self.action_card.name,
            observed,
            "planetary_tsa_computed" if summary["status"] == "computed" else "planetary_tsa_context_insufficient",
            support,
            self.action_card.does_not_prove,
            [
                "Planetary TSA depends on correct planet count, phase convention, speed reference, and sensor position.",
                "Evenly spaced planet phase offsets are an assumption unless explicit phase offsets are provided.",
            ],
            ["Can planet phase assumptions be validated with tachometer/keyphasor metadata or repeated segments?"],
        )
        return finalize_skill_result({"planetary_tsa": summary}, analysis, None, artifacts, [evidence])
