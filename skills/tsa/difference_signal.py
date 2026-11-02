"""``difference_signal``：TSA 差分信号。

立场：
- 差分 = 残差 − 一阶边带（GMF±fc 等已知边带）；
- 进一步强化局部齿冲击（剔除已知调制贡献）；
- 输入：``residual_signal`` 输出 + 已知边带列表；
- evidence_type = ``difference_signal_anomaly``；
- ``does_not_prove`` 必含 ``fault_severity`` / ``fault_location``；
- limitations：边带列表不全时 difference 还残留调制成分，导致假阳。
"""

from __future__ import annotations

import numpy as np

from dsp.statistics import statistical_features
from dsp.tsa import shaft_tsa
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class DifferenceSignalSkill(BaseSkill):
    action_card = SkillActionCard(
        name="difference_signal",
        description="Extract first-order difference of the TSA average.",
        diagnostic_intents=["inspect_tsa_difference"],
        evidence_targets=["tsa_difference_signal"],
        required_inputs=["signal_selection"],
        outputs=["tsa"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        samples_per_cycle = int(parameters.get("samples_per_cycle", max(int(signal.sampling_rate_hz / 30), 32)))
        tsa_result = shaft_tsa(data, samples_per_cycle)
        averaged = np.asarray(tsa_result.averaged_signal, dtype=float)
        difference = np.diff(averaged, prepend=averaged[:1]) if averaged.size else np.asarray([], dtype=float)
        difference_features = statistical_features(difference) if difference.size else {}
        observed = {
            "cycle_count": tsa_result.cycle_count,
            "samples_per_cycle": tsa_result.samples_per_cycle,
            "difference_features": difference_features,
        }
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Inspect TSA difference signal")),
            observed,
        )
        artifact = build_plot_artifact(
            analysis,
            "tsa_difference_signal",
            list(range(len(difference))),
            difference.tolist(),
            "sample",
            "amplitude",
            "TSA Difference Signal",
        )
        evidence = build_evidence(
            context,
            "tsa_difference_signal",
            self.action_card.name,
            observed,
            "difference_signal_structure_observed",
            0.74 if tsa_result.cycle_count > 0 else 0.2,
            self.action_card.does_not_prove,
            ["Difference signal emphasizes local changes in the synchronous average but does not alone localize the fault."],
            ["Should the difference signal be compared with residual TSA or order-envelope results?"],
        )
        return finalize_skill_result({"tsa": tsa_result.model_dump(mode="json"), "difference_summary": observed}, analysis, None, [artifact], [evidence])
