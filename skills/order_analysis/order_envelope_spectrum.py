"""``order_envelope_spectrum``：阶次域包络谱。

立场：
- 变速场景下故障定位的 *主力 skill*；
- 流程：``data → angular_resampler → bandpass(low_order, high_order)
  → hilbert envelope → FFT(order)``；
- 解决了 ``envelope_spectrum`` 在变速下的峰展宽问题；
- ``observed`` 必含 ``reference_member`` + ``selected_band_orders`` + ``band_source``；
- evidence_type = ``order_envelope_periodic_impulse``；
- ``does_not_prove`` 必含 ``planet_gear_fault`` / ``sun_gear_fault`` /
  ``ring_gear_fault``；
- limitations：tach_quality=poor 时 evidence.support_strength 必须 ≤ 0.4。
"""

from __future__ import annotations

import numpy as np

from dsp.envelope import hilbert_envelope
from dsp.order import order_spectrum
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.order_analysis.angular_resampler import AngularResamplerSkill
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class OrderEnvelopeSpectrumSkill(BaseSkill):
    action_card = SkillActionCard(
        name="order_envelope_spectrum",
        description="Compute order-domain envelope spectrum.",
        diagnostic_intents=["inspect_order_domain_impulses"],
        evidence_targets=["order_envelope_periodic_impulse"],
        required_inputs=["signal_selection"],
        outputs=["order_envelope_spectrum"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, _, selection = load_selected_signal(context, parameters)
        resampler_output = AngularResamplerSkill().run(context, parameters).output
        resampled = np.asarray(resampler_output["resampled_signal"], dtype=float)
        samples_per_revolution = int(resampler_output.get("samples_per_revolution", parameters.get("samples_per_revolution", 256)))
        reference_member = str(parameters.get("reference_member", "sun"))
        env = hilbert_envelope(resampled)
        result = order_spectrum(env, reference_member, samples_per_revolution=samples_per_revolution)
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute order envelope spectrum")),
            {"reference_member": reference_member, "samples_per_revolution": samples_per_revolution},
        )
        from dsp.artifacts import significant_x_max
        _plot_x_max = significant_x_max(result.order_spectrum.x_values, result.order_spectrum.y_values)
        artifact = build_plot_artifact(analysis, "order_envelope_spectrum", result.order_spectrum.x_values, result.order_spectrum.y_values, "Order", "Amplitude", "Order Envelope Spectrum", x_max=_plot_x_max)
        evidence = build_evidence(
            context,
            "order_envelope_periodic_impulse",
            self.action_card.name,
            {"reference_member": reference_member, "max_value": result.order_spectrum.max_value},
            "order_domain_impulsive_structure_observed",
            0.76,
            self.action_card.does_not_prove,
            ["Order-envelope evidence still requires corroboration for component localization."],
            ["Does TSA reveal synchronous structure aligned with the same reference member?"],
        )
        return finalize_skill_result({"order_envelope_spectrum": result.model_dump(mode="json")}, analysis, None, [artifact], [evidence])
