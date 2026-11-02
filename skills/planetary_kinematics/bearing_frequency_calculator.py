from __future__ import annotations

import math

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class BearingFrequencyCalculatorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="bearing_frequency_calculator",
        description="Calculate BPFO/BPFI/BSF/FTF bearing references when bearing geometry is supplied.",
        diagnostic_intents=["build_bearing_frequency_reference"],
        evidence_targets=["bearing_frequency_reference"],
        required_inputs=["shaft_speed_hz", "rolling_element_count", "ball_diameter", "pitch_diameter"],
        outputs=["bearing_frequency_reference"],
        does_not_prove=["bearing_fault", "measured_peak_present", "gear_fault"],
        recommended_followups=["peak_to_theory_matcher", "envelope_spectrum", "order_envelope_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        shaft_speed_hz = float(parameters.get("shaft_speed_hz", 0.0))
        n = int(parameters.get("rolling_element_count", 0))
        ball_d = float(parameters.get("ball_diameter", 0.0))
        pitch_d = float(parameters.get("pitch_diameter", 0.0))
        contact_angle_deg = float(parameters.get("contact_angle_deg", 0.0))
        warnings: list[str] = []
        if shaft_speed_hz <= 0 or n <= 0 or ball_d <= 0 or pitch_d <= 0:
            warnings.append("Insufficient bearing geometry or shaft speed; cannot compute bearing references.")
            refs: dict[str, float] = {}
            confidence = 0.2
            support = 0.1
        else:
            ratio = (ball_d / pitch_d) * math.cos(math.radians(contact_angle_deg))
            refs = {
                "ftf_hz": 0.5 * shaft_speed_hz * (1.0 - ratio),
                "bpfo_hz": 0.5 * n * shaft_speed_hz * (1.0 - ratio),
                "bpfi_hz": 0.5 * n * shaft_speed_hz * (1.0 + ratio),
                "bsf_hz": (pitch_d / (2.0 * ball_d)) * shaft_speed_hz * (1.0 - ratio**2),
            }
            confidence = 0.78
            support = 0.75
        output = {
            "shaft_speed_hz": shaft_speed_hz,
            "rolling_element_count": n,
            "ball_diameter": ball_d,
            "pitch_diameter": pitch_d,
            "contact_angle_deg": contact_angle_deg,
            "references_hz": refs,
            "warnings": warnings,
        }
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="bearing_frequency_reference",
            method=self.action_card.name,
            confidence_hint=confidence,
            observed=output,
            supports=[EvidenceSupport(hypothesis="bearing_frequency_reference_available", support_strength=support)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Bearing references require accurate bearing geometry and shaft speed.",
                "Reference frequencies do not prove measured bearing fault peaks exist.",
            ],
            assumptions=["Standard rolling bearing kinematic formulas apply."],
            quality_flags=["insufficient_bearing_geometry" if warnings else "reference_only"],
            recommended_next_questions=["Do envelope spectrum peaks match BPFO/BPFI/BSF/FTF with explicit tolerance?"],
        )
        return SkillResult(output={"bearing_frequency_reference": output}, evidences=[evidence])
