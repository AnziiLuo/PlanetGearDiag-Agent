from __future__ import annotations

import numpy as np

from core.ids import new_evidence_id
from data.preprocessing.signal_reader import SignalReader
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class OutlierScanSkill(BaseSkill):
    action_card = SkillActionCard(
        name="outlier_scan",
        description="Scan robust z-score outliers without deleting possible fault impulses.",
        diagnostic_intents=["check_outlier_risk", "screen_impulsive_artifacts"],
        evidence_targets=["outlier_quality"],
        required_inputs=["signal_id"],
        outputs=["outlier_scan"],
        does_not_prove=["gear_fault", "impulse_origin", "sensor_fault"],
        typical_failure_modes=["true_fault_impulses_flagged", "heavy_tailed_normal_process"],
        recommended_followups=["saturation_check", "time_frequency_peak_tracking", "envelope_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        signal = context.repositories["signal_repository"].get(str(parameters["signal_id"]))
        if signal is None:
            raise ValueError(f"signal not found: {parameters['signal_id']}")
        data = SignalReader(context.repositories["object_store"]).read(signal.file_uri)
        median = np.nanmedian(data, axis=0)
        mad = np.nanmedian(np.abs(data - median), axis=0) + 1e-12
        robust_z = 0.6745 * np.abs(data - median) / mad
        threshold = float(parameters.get("robust_z_threshold", 8.0))
        outlier_mask = robust_z >= threshold
        per_channel = np.mean(outlier_mask, axis=0).round(8).tolist()
        ratio = float(np.mean(outlier_mask))
        output = {
            "robust_z_threshold": threshold,
            "outlier_ratio": ratio,
            "per_channel_outlier_ratio": per_channel,
            "max_robust_z": float(np.nanmax(robust_z)) if robust_z.size else 0.0,
        }
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="outlier_quality",
            method=self.action_card.name,
            confidence_hint=0.9,
            observed=output,
            supports=[
                EvidenceSupport(
                    hypothesis="outlier_risk_screened",
                    support_strength=0.85 if ratio < 0.01 else 0.35,
                )
            ],
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Outliers are not removed because impulsive outliers can be true fault evidence.",
                "Robust z-score can over-flag heavy-tailed vibration processes.",
            ],
            quality_flags=["outlier_ratio_high" if ratio >= 0.01 else "outlier_ratio_low"],
            recommended_next_questions=[
                "Are outliers synchronized with speed or random measurement artifacts?",
                "Should saturation and impulse periodicity be checked next?",
            ],
        )
        return SkillResult(output={"outlier_scan": output}, evidences=[evidence])
