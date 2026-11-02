"""阶段 3 skill ``sliding_window_features``：滑动窗时域特征。

阶段 3 立场：
- 在 ``signal_selection`` 范围内按 ``window_size_sec`` / ``stride_sec`` 滑窗；
- 每个窗口算一组 statistical_features，输出 ``trend`` 序列；
- 用于回答\"特征是否随时间漂移\"，evidence_type =
  ``time_domain_impulsiveness``；
- ``does_not_prove`` 与 ``statistical_features`` 一致；
- limitations 必须提示：滑动窗口仅暴露趋势，不能区分故障件与工况漂移。
"""

from __future__ import annotations

from dsp.statistics import sliding_rms
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_evidence,
    build_plot_artifact,
    finalize_skill_result,
    load_selected_signal,
)


class SlidingWindowFeaturesSkill(BaseSkill):
    action_card = SkillActionCard(
        name="sliding_window_features",
        description="Compute sliding-window RMS features.",
        diagnostic_intents=["inspect_time_localized_variation"],
        evidence_targets=["time_localized_impulsiveness"],
        required_inputs=["signal_selection"],
        outputs=["sliding_features"],
        does_not_prove=["gear_fault", "fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        window_size = int(parameters.get("window_size", max(int(signal.sampling_rate_hz // 2), 1)))
        rms_values = sliding_rms(data, window_size)
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Inspect sliding RMS changes")),
            {"window_size": window_size, "rms_values": rms_values},
        )
        artifact = build_plot_artifact(
            analysis,
            "sliding_rms",
            list(range(len(rms_values))),
            rms_values,
            "window_index",
            "rms",
            "Sliding RMS",
        )
        evidence = build_evidence(
            context,
            "time_localized_impulsiveness",
            self.action_card.name,
            {"window_size": window_size, "rms_values": rms_values[:20]},
            "time_variation_observed",
            0.65,
            self.action_card.does_not_prove,
            ["Sliding RMS indicates variation but not root cause."],
            ["Should frequency-domain evidence be computed on the highest-quality segment?"],
        )
        return finalize_skill_result({"window_size": window_size, "rms_values": rms_values}, analysis, None, [artifact], [evidence])
