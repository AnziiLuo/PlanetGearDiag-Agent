"""阶段 3 skill ``statistical_features``：时域统计特征。

阶段 3 立场：
- 用于回答 ``summarize_time_domain_behavior``，输出 evidence_type =
  ``time_domain_impulsiveness``；
- 计算 RMS、峰值、峰峰值、kurtosis、crest factor、skewness 等 7 项基础特征；
- ``does_not_prove`` 必含 ``gear_fault`` / ``fault_location`` / ``fault_severity`` ——
  时域统计无法定位行星齿轮故障件，仅提示\"冲击倾向\"。

调用方需要在 LLM 解读时附带 ``signal_selection.segment_id``，确保使用阶段 2
SegmentQualityRanker 推荐的稳态段；变速段 kurtosis 会被随机扰动放大。
"""

from __future__ import annotations

from schemas.skill_schema import SkillActionCard
from dsp.statistics import statistical_features as compute_features
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_evidence,
    build_plot_artifact,
    finalize_skill_result,
    load_selected_signal,
)


class StatisticalFeaturesSkill(BaseSkill):
    action_card = SkillActionCard(
        name="statistical_features",
        description="Compute deterministic time-domain statistical features.",
        diagnostic_intents=["summarize_time_domain_behavior"],
        evidence_targets=["time_domain_impulsiveness"],
        required_inputs=["signal_selection"],
        outputs=["features"],
        does_not_prove=["gear_fault", "fault_location", "fault_severity"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        features = compute_features(data)
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Summarize time-domain features")),
            {"features": features},
        )
        artifact = build_plot_artifact(
            analysis,
            "time_waveform",
            list(range(len(data))),
            data.tolist(),
            "sample",
            "amplitude",
            "Time Domain Waveform",
        )
        evidence = build_evidence(
            context,
            "time_domain_impulsiveness",
            self.action_card.name,
            features,
            "time_domain_behavior_observed",
            0.7,
            self.action_card.does_not_prove,
            ["Time-domain features alone do not localize a gear component."],
            ["Do spectral methods reveal mesh-related structure consistent with these statistics?"],
        )
        return finalize_skill_result({"features": features}, analysis, None, [artifact], [evidence])
