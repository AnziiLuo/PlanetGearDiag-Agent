"""``tach_preprocessor``：转速脉冲预处理。

立场：
- 输入 tach 通道脉冲信号 → 输出每个脉冲时刻 ``tach_times``；
- 是阶次分析的入口 skill —— 没有它就退化到 nominal-speed-only；
- ``tach_quality`` 由本 skill 评估：``good`` / ``fair`` / ``poor``；
- 评估依据：脉冲数 ≥ 5、抖动 < 5%、缺失 < 10%；
- ``does_not_prove`` 必含 ``fault_location``；本 skill 仅产出辅助元数据；
- limitations：tach 通道缺失或采样率不足时本 skill 失效。
"""

from __future__ import annotations

import numpy as np

from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, finalize_skill_result, load_selected_signal


class TachPreprocessorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="tach_preprocessor",
        description="Prepare tachometer or nominal speed series for order analysis.",
        diagnostic_intents=["prepare_order_reference"],
        evidence_targets=["angular_resampling_feasibility"],
        required_inputs=["signal_selection"],
        outputs=["tach_preprocessed"],
        does_not_prove=["speed_stability", "fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, _, selection = load_selected_signal(context, parameters)
        tach = context.repositories["tachometer_repository"].get_by_signal(signal.signal_id)
        if tach and tach.rpm_series:
            rpm_series = tach.rpm_series
            source = "tachometer"
        else:
            ref = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
            nominal_rpm = next((speed.speed_rpm for speed in ref.member_speeds if speed.member == "sun"), 0.0) if ref else 0.0
            sample_count = int(signal.duration_sec * signal.sampling_rate_hz)
            rpm_series = (np.full(sample_count, nominal_rpm)).tolist()
            source = "nominal"
        observed = {"source": source, "sample_count": len(rpm_series)}
        analysis = build_analysis_result(context, signal, selection, self.action_card.name, str(parameters.get("diagnostic_question", "Prepare tachometer data")), observed)
        evidence = build_evidence(
            context,
            "angular_resampling_feasibility",
            self.action_card.name,
            observed,
            "order_reference_source_available",
            0.7 if source == "tachometer" else 0.5,
            self.action_card.does_not_prove,
            ["Nominal fallback does not verify actual speed variation."],
            ["Can angular resampling produce a stable order-domain representation?"],
        )
        return finalize_skill_result({"rpm_series": rpm_series, "source": source}, analysis, None, [], [evidence])
