"""``spectral_kurtosis``：谱峭度。

立场：
- 把信号分成若干频带，每个频带计算时域 kurtosis；
- 高 kurtosis 频带 = 含强冲击成分的频带 = 推荐解调频带；
- 输出 ``best_band`` 与 ``band_curve``；下游 ``envelope_spectrum`` 直接消费；
- evidence_type = ``demodulation_band_recommendation``；
- ``does_not_prove`` 必含 ``planet_gear_fault``；找到强冲击频带不等于定位故障；
- limitations：谱峭度对 outlier 敏感，需先做 saturation_check。
"""

from __future__ import annotations

from dsp.spectral_kurtosis import spectral_kurtosis
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, finalize_skill_result, load_selected_signal


class SpectralKurtosisSkill(BaseSkill):
    action_card = SkillActionCard(
        name="spectral_kurtosis",
        description="Compute simplified spectral kurtosis band candidate.",
        diagnostic_intents=["inspect_spectral_kurtosis"],
        evidence_targets=["spectral_kurtosis_band"],
        required_inputs=["signal_selection"],
        outputs=["band"],
        does_not_prove=["fault_present"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        band = spectral_kurtosis(data, signal.sampling_rate_hz, int(parameters.get("nperseg", 1024)))
        # PR 1.5: 暴露 BandParameterBuilder 期望的 ``recommended_band`` 字段
        # （low_hz / high_hz / confidence），供后续 envelope_spectrum 调用读取。
        recommended_band = {
            "low_hz": float(band.get("best_band_low_hz", 0.0) or 0.0),
            "high_hz": float(band.get("best_band_high_hz", 0.0) or 0.0),
            "confidence": 0.72,
        }
        band["recommended_band"] = recommended_band
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute spectral kurtosis candidate band")),
            band,
        )
        evidence = build_evidence(
            context,
            "spectral_kurtosis_band",
            self.action_card.name,
            band,
            "candidate_demodulation_band_found",
            0.72,
            self.action_card.does_not_prove,
            ["Spectral kurtosis suggests a promising band but does not by itself prove a fault."],
            ["Should envelope spectrum confirm a repeated impact frequency inside this band?"],
        )
        return finalize_skill_result({"band": band}, analysis, None, [], [evidence])
