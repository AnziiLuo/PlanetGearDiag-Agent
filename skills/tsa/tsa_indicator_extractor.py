"""``tsa_indicator_extractor``：TSA 指标提取。

立场：
- 在 TSA averaged / 残差信号上提取基础统计 + 齿轮高阶矩指标 FM4 / M6A / M8A
  （``dsp.higher_order_gear_metrics``，定义在残差信号上，正是其标准用法）；
- 是 ``gear_condition_indicators`` 的 TSA-specific（残差）版本；
- NA4 需运行基线方差，本 skill 暂不提供 → 返回 None（不臆造）；
- 输出 dict[str, float]，由 LLM 解读；
- evidence_type = ``tsa_indicator_set``；
- ``does_not_prove`` 必含 ``fault_severity``；
- limitations：指标值在不同齿轮组之间不可直接比较，建议自基线对比。
"""

from __future__ import annotations

import numpy as np

from dsp.statistics import higher_order_gear_metrics, statistical_features
from dsp.tsa import shaft_tsa
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class TsaIndicatorExtractorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="tsa_indicator_extractor",
        description="Extract gear condition indicators (basic stats + residual FM4/M6A/M8A) from TSA results.",
        diagnostic_intents=["extract_tsa_indicators"],
        evidence_targets=["tsa_residual_indicator"],
        required_inputs=["signal_selection"],
        outputs=["tsa"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        samples_per_cycle = int(parameters.get("samples_per_cycle", max(int(signal.sampling_rate_hz / 30), 32)))
        tsa_result = shaft_tsa(data, samples_per_cycle)
        averaged = np.asarray(tsa_result.averaged_signal, dtype=float)
        residual = np.asarray(tsa_result.residual_signal, dtype=float)
        averaged_features = statistical_features(averaged) if averaged.size else {}
        residual_features = statistical_features(residual) if residual.size else {}
        residual_rms_ratio = residual_features.get("rms", 0.0) / max(averaged_features.get("rms", 1e-12), 1e-12)
        # 齿轮高阶矩指标定义在残差信号上 —— 这里是其标准用法（区别于 gear_condition_indicators 的原始信号近似）。
        gear_metrics = higher_order_gear_metrics(residual) if residual.size else {"fm4": 0.0, "m6a": 0.0, "m8a": 0.0, "na4": None}
        observed = {
            "cycle_count": tsa_result.cycle_count,
            "samples_per_cycle": tsa_result.samples_per_cycle,
            "averaged_features": averaged_features,
            "residual_features": residual_features,
            "residual_rms_ratio": residual_rms_ratio,
            "residual_fm4": gear_metrics["fm4"],
            "residual_m6a": gear_metrics["m6a"],
            "residual_m8a": gear_metrics["m8a"],
            "residual_na4": gear_metrics["na4"],
            # C3: 无 tach 时相位漂移抹平冲击, mapper 对局部故障 refute ×0.3 据此判定。
            "tach_based": bool(getattr(signal, "tachometer_available", False)),
        }
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Extract TSA indicators")),
            observed,
        )
        artifact = build_plot_artifact(
            analysis,
            "tsa_residual_indicator",
            list(range(len(tsa_result.averaged_signal))),
            tsa_result.averaged_signal,
            "sample",
            "amplitude",
            "TSA Averaged Signal",
        )
        evidence = build_evidence(
            context,
            "tsa_residual_indicator",
            self.action_card.name,
            observed,
            "tsa_residual_structure_observed",
            0.78 if tsa_result.cycle_count > 0 else 0.2,
            self.action_card.does_not_prove,
            ["TSA indicators characterize synchronous structure but do not alone locate the fault source."],
            ["Should residual or difference TSA be compared across segments or against order-envelope evidence?"],
        )
        return finalize_skill_result({"tsa": tsa_result.model_dump(mode="json"), "indicators": observed}, analysis, None, [artifact], [evidence])
