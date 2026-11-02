from __future__ import annotations

from core.config import get_planetary_default_max_harmonic
from core.ids import new_evidence_id
from dsp.planetary import (
    calculate_mesh_frequency,
    generate_fault_characteristic_frequencies,
    generate_sideband_candidates,
    solve_simple_planetary,
)
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.gear_config_validator import resolve_gear_config
from skills.skill_result import SkillResult


class FaultFrequencyCalculatorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="fault_frequency_calculator",
        description="Build candidate planetary gear fault-frequency families (sun/planet/ring LFCF, incl. 2x planet) from kinematic references.",
        diagnostic_intents=["build_fault_frequency_candidates"],
        evidence_targets=["fault_frequency_reference"],
        required_inputs=[],
        outputs=["fault_frequency_candidates"],
        does_not_prove=["measured_peak_present", "gear_fault", "fault_location"],
        recommended_followups=["peak_to_theory_matcher", "gmf_sideband_detector", "order_reference_builder"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        config = resolve_gear_config(context, parameters)
        speed_map = solve_simple_planetary(config)
        # caller 未给 max_gmf_harmonic 时回落到 dsp_thresholds.yaml
        harmonic_count = int(parameters.get("max_gmf_harmonic", get_planetary_default_max_harmonic(default=5)))
        mesh = calculate_mesh_frequency(config, speed_map, harmonic_count=harmonic_count)
        sidebands = generate_sideband_candidates(config, speed_map)
        # 按构件命名的局部故障特征频率 (Feng-Zuo LFCF)，用于把实测峰判别到 sun/planet/ring。
        fault_freqs = generate_fault_characteristic_frequencies(config, speed_map)
        fault_by_name = {c.name: c.value_hz for c in fault_freqs}
        gmf_hz = mesh["value_hz"]
        orders = [-3, -2, -1, 1, 2, 3]
        families = [
            {
                "name": "gmf_harmonics",
                "frequencies_hz": mesh["harmonics_hz"],
                "interpretation": "gear mesh harmonic reference only",
            },
            {
                "name": "carrier_sidebands_around_gmf",
                "center_hz": gmf_hz,
                "spacing_hz": abs(speed_map["carrier"]),
                "orders": orders,
                "interpretation": "transfer-path / carrier modulation; present even in healthy planetary sets (NOT a fault discriminator)",
            },
            {
                "name": "sun_local_fault_sidebands_around_gmf",
                "center_hz": gmf_hz,
                "spacing_hz": fault_by_name.get("sun_local_fault", 0.0),
                "orders": orders,
                "interpretation": "sun gear local fault LFCF = N_p*fm/Zs",
            },
            {
                "name": "planet_local_fault_sidebands_around_gmf",
                "center_hz": gmf_hz,
                "spacing_hz": fault_by_name.get("planet_local_fault", 0.0),
                "orders": orders,
                "interpretation": "planet gear local fault LFCF = fm/Zp (single mesh)",
            },
            {
                "name": "planet_local_fault_2x_sidebands_around_gmf",
                "center_hz": gmf_hz,
                "spacing_hz": fault_by_name.get("planet_local_fault_2x", 0.0),
                "orders": orders,
                "interpretation": "planet double-mesh (sun+ring) 2*fm/Zp -- primary planet fault feature",
            },
            {
                "name": "ring_local_fault_sidebands_around_gmf",
                "center_hz": gmf_hz,
                "spacing_hz": fault_by_name.get("ring_local_fault", 0.0),
                "orders": orders,
                "interpretation": "ring gear local fault LFCF = N_p*fm/Zr",
            },
        ]
        output = {
            "member_speeds_hz": speed_map,
            "mesh_frequency": mesh,
            # sideband_candidates = 运动学候选 + 故障 LFCF，与 sideband_candidate_generator 口径一致
            "sideband_candidates": [item.model_dump(mode="json") for item in (sidebands + fault_freqs)],
            "fault_characteristic_frequencies": [item.model_dump(mode="json") for item in fault_freqs],
            "families": families,
        }
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="fault_frequency_reference",
            method=self.action_card.name,
            confidence_hint=0.82,
            observed=output,
            supports=[EvidenceSupport(hypothesis="fault_frequency_reference_available", support_strength=0.8)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Candidate frequencies are theoretical references, not measured fault evidence.",
                "Component localization requires matching measured peaks and independent supporting evidence.",
                "Sun/ring LFCF assume equal planet load sharing and require planet_count.",
            ],
            assumptions=["Simple single-stage planetary kinematics and nominal speed are valid."],
            quality_flags=["reference_only"],
            recommended_next_questions=[
                "Do observed peaks match any candidate family within explicit tolerance?",
                "Do sidebands persist in order-domain evidence?",
            ],
        )
        return SkillResult(output={"fault_frequency_candidates": output}, evidences=[evidence])
