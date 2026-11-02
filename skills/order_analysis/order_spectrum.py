"""``order_spectrum``：阶次域频谱。

立场：
- 在 ``angular_resampler`` 输出上做 FFT，横轴为 ``order``（每转 N 阶）；
- 变速场景下比时间域 FFT 鲁棒得多；
- ``reference_member`` 必填（sun / planet / carrier / input_shaft）；
- ``observed`` 必须显式记录 ``reference_member`` + ``samples_per_rev`` + ``rev_count``；
- evidence_type = ``order_domain_peak_family``；
- ``does_not_prove`` 必含 ``fault_location``；阶次峰本身不能定位故障件。
"""

from __future__ import annotations

import numpy as np

from dsp.order import order_spectrum
from dsp.peaks import detect_peaks
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.order_analysis.angular_resampler import AngularResamplerSkill
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_peak_table, build_plot_artifact, finalize_skill_result, load_selected_signal


class OrderSpectrumSkill(BaseSkill):
    action_card = SkillActionCard(
        name="order_spectrum",
        description="Compute order spectrum from angularly resampled signal.",
        diagnostic_intents=["inspect_order_domain_peaks"],
        evidence_targets=["order_domain_peak_family"],
        required_inputs=["signal_selection"],
        outputs=["order_spectrum"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, _, selection = load_selected_signal(context, parameters)
        resampler_output = AngularResamplerSkill().run(context, parameters).output
        resampled = resampler_output["resampled_signal"]
        samples_per_revolution = int(resampler_output.get("samples_per_revolution", parameters.get("samples_per_revolution", 256)))
        reference_member = str(parameters.get("reference_member", "sun"))
        result = order_spectrum(
            np.asarray(resampled, dtype=float),
            reference_member,
            samples_per_revolution=samples_per_revolution,
        )
        peaks = detect_peaks(result.order_spectrum.x_values, result.order_spectrum.y_values, self.action_card.name, float(parameters.get("min_prominence", 0.0)))
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute order spectrum")),
            {"reference_member": reference_member, "samples_per_revolution": samples_per_revolution},
        )
        peak_table = build_peak_table(analysis, "order", peaks)
        from dsp.artifacts import significant_x_max
        _plot_x_max = significant_x_max(result.order_spectrum.x_values, result.order_spectrum.y_values)
        artifact = build_plot_artifact(analysis, "order_spectrum", result.order_spectrum.x_values, result.order_spectrum.y_values, "Order", "Amplitude", "Order Spectrum", x_max=_plot_x_max)
        evidence = build_evidence(
            context,
            "order_domain_peak_family",
            self.action_card.name,
            {"top_peaks": [peak.model_dump() for peak in peaks[:10]], "reference_member": reference_member},
            "order_domain_components_observed",
            0.78,
            self.action_card.does_not_prove,
            ["Order peaks require an explicit reference member and do not alone identify a faulted component."],
            ["Does order-envelope analysis show impulsive structure at the same reference order?"],
        )
        return finalize_skill_result({"order_spectrum": result.model_dump(mode="json")}, analysis, peak_table, [artifact], [evidence])
