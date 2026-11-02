"""``angular_resampler``：等角度重采样。

立场：
- 把 *时间均匀采样* 信号转成 *角度均匀采样*（同一个轴的每转 N 个点）；
- 依赖 ``tach_preprocessor`` 输出的 ``tach_times``；
- 算法：cubic spline interpolate to angular grid；
- 输出 ``resampled_signal`` + ``samples_per_rev`` + ``rev_count``；
- 不产出诊断 evidence，是 ``order_spectrum`` 与 ``order_envelope_spectrum`` 的前置；
- limitations：tach 缺段或转速极慢时，重采样网格不均匀，下游频谱失真。
"""

from __future__ import annotations

import numpy as np

from dsp.order import angular_resample
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.order_analysis.tach_preprocessor import TachPreprocessorSkill
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class AngularResamplerSkill(BaseSkill):
    action_card = SkillActionCard(
        name="angular_resampler",
        description="Resample a signal into angle domain.",
        diagnostic_intents=["prepare_order_domain_signal"],
        evidence_targets=["angular_resampling_feasibility"],
        required_inputs=["signal_selection"],
        outputs=["resampled_signal"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        tach_result = TachPreprocessorSkill().run(context, parameters)
        rpm_series = np.asarray(tach_result.output["rpm_series"], dtype=float)
        if rpm_series.size != data.size:
            rpm_series = np.interp(np.linspace(0, rpm_series.size - 1, data.size), np.arange(rpm_series.size), rpm_series)
        samples_per_revolution = int(parameters.get("samples_per_revolution", 256))
        resampled = angular_resample(data, rpm_series, signal.sampling_rate_hz, samples_per_revolution=samples_per_revolution)
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Angular resample signal")),
            {"sample_count": len(resampled), "samples_per_revolution": samples_per_revolution},
        )
        artifact = build_plot_artifact(analysis, "angular_resampled", list(range(len(resampled))), resampled.tolist(), "sample", "amplitude", "Angular Resampled Signal")
        evidence = build_evidence(
            context,
            "angular_resampling_feasibility",
            self.action_card.name,
            {"sample_count": len(resampled), "samples_per_revolution": samples_per_revolution},
            "signal_resampled_to_angle_domain",
            0.75,
            self.action_card.does_not_prove,
            ["Resampling quality depends on the quality of the speed reference."],
            ["Does order spectrum reveal narrower peaks than time-domain FFT?"],
        )
        return finalize_skill_result(
            {"resampled_signal": resampled.tolist(), "samples_per_revolution": samples_per_revolution},
            analysis,
            None,
            [artifact],
            [evidence],
        )
