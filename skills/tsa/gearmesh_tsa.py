"""``gearmesh_tsa``：齿轮啮合同步平均。

立场：
- 把信号按 *齿轮转过 1 齿* 同步平均（每齿一个周期）；
- 等价于把 GMF 周期作为同步参考；
- 用于诊断单个齿磨损或剥落（每个齿对应一个相位 bin）；
- ``observed`` 必含 ``tooth_count`` + ``samples_per_tooth`` + ``cycle_count``；
- evidence_type = ``per_tooth_signature``；
- ``does_not_prove`` 必含 ``planet_gear_fault`` / ``fault_severity``；
- limitations：本 skill 对哪个齿轮（sun / planet / ring）不敏感，只显示\"齿位异常\"。
"""

from __future__ import annotations

import numpy as np

from dsp.statistics import statistical_features
from dsp.tsa import shaft_tsa
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class GearmeshTsaSkill(BaseSkill):
    action_card = SkillActionCard(
        name="gearmesh_tsa",
        description="Compute a simplified gearmesh-synchronous average using mesh-frequency-based cycle sizing.",
        diagnostic_intents=["inspect_synchronous_structure"],
        evidence_targets=["gearmesh_synchronous_average"],
        required_inputs=["signal_selection"],
        outputs=["tsa"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        reference = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
        if reference is None or reference.mesh_frequency.value_hz <= 0.0:
            raise ValueError("theoretical reference with mesh frequency is required")
        samples_per_cycle = int(parameters.get("samples_per_cycle", max(int(signal.sampling_rate_hz / reference.mesh_frequency.value_hz), 16)))
        tsa_result = shaft_tsa(data, samples_per_cycle)
        averaged = np.asarray(tsa_result.averaged_signal, dtype=float)
        averaged_features = statistical_features(averaged) if averaged.size else {}
        observed = {
            "cycle_count": tsa_result.cycle_count,
            "samples_per_cycle": tsa_result.samples_per_cycle,
            "mesh_frequency_hz": reference.mesh_frequency.value_hz,
            "averaged_features": averaged_features,
            # C3: 无 tach 时相位漂移抹平冲击, mapper 对局部故障 refute ×0.3 据此判定。
            "tach_based": bool(getattr(signal, "tachometer_available", False)),
        }
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute gearmesh TSA")),
            observed,
        )
        artifact = build_plot_artifact(
            analysis,
            "gearmesh_tsa",
            list(range(len(tsa_result.averaged_signal))),
            tsa_result.averaged_signal,
            "sample",
            "amplitude",
            "Gearmesh TSA",
        )
        evidence = build_evidence(
            context,
            "gearmesh_synchronous_average",
            self.action_card.name,
            observed,
            "gearmesh_synchronous_structure_observed",
            0.77 if tsa_result.cycle_count > 0 else 0.2,
            self.action_card.does_not_prove,
            ["Gearmesh TSA summarizes mesh-synchronous structure but does not alone locate the fault source."],
            ["Should the gearmesh TSA be compared with GMF sidebands or residual TSA evidence?"],
        )
        return finalize_skill_result({"tsa": tsa_result.model_dump(mode="json"), "gearmesh_summary": observed}, analysis, None, [artifact], [evidence])
