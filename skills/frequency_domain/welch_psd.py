"""``welch_psd``：Welch 功率谱密度。

立场：
- 比 FFT 更稳健的频谱估计（分段平均，方差小）；
- 推荐参数：由 ParameterAgent 显式传入；直接调用时回落到稳定 ``nperseg=1024``；
- 用于回答 ``build_frequency_domain_overview``；
- ``does_not_prove`` 与裸 FFT 一致；
- 短信号 / 段长不足时退化到 FFT；caller 在 evidence.observed 中显式记录 ``nperseg``。
"""

from __future__ import annotations

from dsp.peaks import detect_peaks
from dsp.spectral import welch_psd
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_peak_table, build_plot_artifact, finalize_skill_result, load_selected_signal
from skills.frequency_domain._spectral_defaults import resolve_direct_welch_nperseg


class WelchPsdSkill(BaseSkill):
    action_card = SkillActionCard(
        name="welch_psd",
        description="Compute robust Welch PSD.",
        diagnostic_intents=["inspect_psd_peak_family"],
        evidence_targets=["psd_peak_family"],
        required_inputs=["signal_selection"],
        outputs=["psd"],
        does_not_prove=["gear_fault", "specific_fault_component"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        nperseg, nperseg_source = resolve_direct_welch_nperseg(parameters, len(data))
        overlap = float(parameters.get("overlap", 0.5))
        noverlap_limit = max(nperseg - 1, 0)
        overlap = min(max(overlap, 0.0), 0.95 if noverlap_limit else 0.0)
        spectrum = welch_psd(data, signal.sampling_rate_hz, nperseg=nperseg, overlap=overlap, max_freq_hz=parameters.get("max_freq_hz"))
        peaks = detect_peaks(spectrum.x_values, spectrum.y_values, self.action_card.name, float(parameters.get("min_prominence", 0.0)))
        analysis = build_analysis_result(context, signal, selection, self.action_card.name, str(parameters.get("diagnostic_question", "Build Welch PSD")), {"nperseg": nperseg, "nperseg_source": nperseg_source, "overlap": overlap})
        peak_table = build_peak_table(analysis, "hz", peaks)
        artifact = build_plot_artifact(analysis, "welch_psd", spectrum.x_values, spectrum.y_values, "Hz", "PSD", "Welch PSD")
        evidence = build_evidence(
            context,
            "psd_peak_family",
            self.action_card.name,
            {"top_peaks": [peak.model_dump() for peak in peaks[:10]], "nperseg": nperseg, "nperseg_source": nperseg_source},
            "robust_frequency_components_observed",
            0.78,
            self.action_card.does_not_prove,
            ["PSD peaks reveal persistent components but do not by themselves identify a faulted member."],
            ["Do any peaks align with theoretical GMF or sideband references?"],
        )
        return finalize_skill_result({"psd": spectrum.model_dump(mode="json")}, analysis, peak_table, [artifact], [evidence])
