from __future__ import annotations

import numpy as np

from core.ids import new_evidence_id
from data.preprocessing.signal_reader import SignalReader
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class ChannelConsistencyCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="channel_consistency_check",
        description="Check multi-channel RMS and correlation consistency before multi-sensor diagnosis.",
        diagnostic_intents=["check_channel_consistency", "screen_sensor_mounting_issue"],
        evidence_targets=["channel_consistency_quality"],
        required_inputs=["signal_id"],
        outputs=["channel_consistency"],
        does_not_prove=["gear_fault", "sensor_calibration_verified", "source_location"],
        typical_failure_modes=["different_sensor_positions", "intentional_channel_scaling"],
        recommended_followups=["multi_channel_coherence"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        signal = context.repositories["signal_repository"].get(str(parameters["signal_id"]))
        if signal is None:
            raise ValueError(f"signal not found: {parameters['signal_id']}")
        data = SignalReader(context.repositories["object_store"]).read(signal.file_uri)
        if data.ndim == 1:
            data = data.reshape(-1, 1)
        rms = np.sqrt(np.mean(np.square(data), axis=0))
        rms_ratio = float(np.max(rms) / (np.min(rms) + 1e-12)) if rms.size else 0.0
        if data.shape[1] >= 2:
            corr = np.corrcoef(data, rowvar=False)
            off_diag = corr[np.triu_indices_from(corr, k=1)]
            mean_abs_corr = float(np.nanmean(np.abs(off_diag))) if off_diag.size else 1.0
        else:
            mean_abs_corr = 1.0
        output = {
            "channel_count": int(data.shape[1]),
            "rms_per_channel": rms.round(8).tolist(),
            "rms_ratio": rms_ratio,
            "mean_abs_correlation": mean_abs_corr,
            "is_consistent": bool(rms_ratio < 20.0),
        }
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="channel_consistency_quality",
            method=self.action_card.name,
            confidence_hint=0.85,
            observed=output,
            supports=[
                EvidenceSupport(
                    hypothesis="channels_are_usable_for_consistency_checks",
                    support_strength=0.8 if output["is_consistent"] else 0.25,
                )
            ],
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Different sensor positions can naturally produce different RMS levels.",
                "Correlation is a screening metric and does not replace transfer-path analysis.",
            ],
            quality_flags=["channel_rms_imbalance" if not output["is_consistent"] else "channel_consistency_screened"],
            recommended_next_questions=[
                "Do coherent frequency bands match theoretical gearmesh or bearing features?",
                "Is the sensor layout sufficient for source localization?",
            ],
        )
        return SkillResult(output={"channel_consistency": output}, evidences=[evidence])
