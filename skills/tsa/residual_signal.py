"""``residual_signal``：TSA 残差信号。

立场：
- 残差 = TSA 输出 − 基波及其谐波（直至 N 阶）；
- 强化\"非同步成分\"，便于检测局部齿故障；
- 输入：``shaft_tsa`` / ``gearmesh_tsa`` 的 averaged signal；
- evidence_type = ``residual_signal_anomaly``；
- ``does_not_prove`` 必含 ``fault_severity``；残差能量高仅说明\"非同步成分增加\"；
- limitations：残差对噪声敏感，需先做 saturation_check。
"""

from __future__ import annotations

import numpy as np

from dsp.statistics import statistical_features
from dsp.tsa import shaft_tsa
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class ResidualSignalSkill(BaseSkill):
    action_card = SkillActionCard(
        name="residual_signal",
        description="Return TSA residual signal summary.",
        diagnostic_intents=["inspect_tsa_residual"],
        evidence_targets=["tsa_residual_indicator"],
        required_inputs=["signal_selection"],
        outputs=["tsa"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        samples_per_cycle = int(parameters.get("samples_per_cycle", max(int(signal.sampling_rate_hz / 30), 32)))
        tsa_result = shaft_tsa(data, samples_per_cycle)
        residual = np.asarray(tsa_result.residual_signal, dtype=float)
        residual_features = statistical_features(residual) if residual.size else {}
        observed = {
            "cycle_count": tsa_result.cycle_count,
            "samples_per_cycle": tsa_result.samples_per_cycle,
            "residual_features": residual_features,
            # C3: 无 tach 时相位漂移抹平冲击, mapper 对局部故障 refute ×0.3 据此判定。
            "tach_based": bool(getattr(signal, "tachometer_available", False)),
        }
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Inspect TSA residual signal")),
            observed,
        )
        artifact = build_plot_artifact(
            analysis,
            "tsa_residual_signal",
            list(range(len(tsa_result.residual_signal))),
            tsa_result.residual_signal,
            "sample",
            "amplitude",
            "TSA Residual Signal",
        )
        evidence = build_evidence(
            context,
            "tsa_residual_signal",
            self.action_card.name,
            observed,
            "residual_impulsive_content_observed",
            0.76 if tsa_result.cycle_count > 0 else 0.2,
            self.action_card.does_not_prove,
            ["Residual TSA content highlights non-synchronous structure but does not alone localize the fault."],
            ["Should residual indicators be compared across segments or against envelope evidence?"],
        )
        return finalize_skill_result({"tsa": tsa_result.model_dump(mode="json"), "residual_summary": observed}, analysis, None, [artifact], [evidence])
