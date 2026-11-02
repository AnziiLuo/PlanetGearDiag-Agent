"""阶段 3 skill ``gear_condition_indicators``：齿轮状态指标。

立场：
- 计算 crest/kurtosis/rms + 高阶矩齿轮指标 FM4 / M6A / M8A（``dsp.higher_order_gear_metrics``）；
- 注意：本 skill 在 *原始选段* 上算，是 *粗近似*；FM4/M6A/M8A 的标准定义基于 TSA **残差**信号，
  残差版请用 ``tsa_indicator_extractor``（已接同一函数）；
- NA4 需运行基线方差，本 skill 不臆造（返回 None）；
- ``does_not_prove`` 必含 ``fault_severity`` —— 指标值高仅说明"非同步/冲击成分增加"；
- limitations 必须提示：FM4/NA4 阈值与齿数 / 载荷强相关，不能用绝对阈值判故障。
"""

from __future__ import annotations

from dsp.statistics import higher_order_gear_metrics, statistical_features
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, finalize_skill_result, load_selected_signal


class GearConditionIndicatorsSkill(BaseSkill):
    action_card = SkillActionCard(
        name="gear_condition_indicators",
        description="Compute gear condition indicators (crest/kurtosis/rms + FM4/M6A/M8A) from the selected signal.",
        diagnostic_intents=["estimate_gear_condition_indicators"],
        evidence_targets=["gear_condition_indicator"],
        required_inputs=["signal_selection"],
        outputs=["indicators"],
        does_not_prove=["gear_fault", "specific_fault_type"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        features = statistical_features(data)
        gear_metrics = higher_order_gear_metrics(data)
        indicators = {
            "crest_factor": features["crest_factor"],
            "kurtosis": features["kurtosis"],
            "rms": features["rms"],
            "fm4": gear_metrics["fm4"],
            "m6a": gear_metrics["m6a"],
            "m8a": gear_metrics["m8a"],
            "na4": gear_metrics["na4"],  # None: 无运行基线方差时不臆造
        }
        analysis = build_analysis_result(
            context, signal, selection, self.action_card.name, str(parameters.get("diagnostic_question", "Compute gear condition indicators")), indicators
        )
        evidence = build_evidence(
            context,
            "gear_condition_indicator",
            self.action_card.name,
            indicators,
            "basic_condition_indicators_available",
            0.6,
            self.action_card.does_not_prove,
            [
                "FM4/M6A/M8A here are computed on the RAW selected signal (approximation); the standard residual-based form requires TSA -> use tsa_indicator_extractor.",
                "NA4 requires a run-history baseline variance and is not fabricated (None when unavailable).",
            ],
            ["Do PSD or envelope methods provide corroborating periodic evidence?"],
        )
        return finalize_skill_result({"indicators": indicators}, analysis, None, [], [evidence])
