"""skill ``envelope_spectrum``: 带通 + Hilbert + FFT 包络谱.

立场:
- 故障定位的 *主力 skill*;
- 流程: ``data -> bandpass(low,high) -> hilbert envelope -> [optional square] -> FFT``;
- ``low_hz`` / ``high_hz`` 来源 (``band_source``) 必须显式记录:
  ``spectral_kurtosis`` / ``fast_kurtogram`` / ``user_input`` / ``theoretical_reference``;
- ``does_not_prove`` 必含 ``planet_gear_fault`` / ``sun_gear_fault`` / ``ring_gear_fault``;
- limitations 必含 "包络谱依赖解调频带选择";
- 变速场景下需用 ``order_envelope_spectrum`` 替代.

PR (envelope refactor P2.2 + P2.4):
- 合并原 ``squared_envelope_spectrum`` 为 ``squared: bool`` 参数, 走分支 evidence_type =
  ``squared_envelope_periodic_impulse`` (squared=True) vs ``envelope_periodic_impulse``;
- 平方运算放大冲击, 但破坏线性叠加 -> 多源调制时峰位可能漂移;
- 同时输出时域包络曲线作为辅助 artifact (继承原 ``hilbert_envelope`` 的唯一价值).
"""

from __future__ import annotations

import numpy as np

from dsp.peaks import detect_peaks_configured
from dsp.envelope import envelope_spectrum
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import annotate_with_speed_refinement, build_analysis_result, build_evidence, build_family_summary, build_peak_table, build_plot_artifact, finalize_skill_result, load_selected_signal


class EnvelopeSpectrumSkill(BaseSkill):
    action_card = SkillActionCard(
        name="envelope_spectrum",
        description="Compute envelope spectrum (optionally squared) with time-domain envelope artifact.",
        diagnostic_intents=["inspect_periodic_impulses"],
        evidence_targets=["envelope_periodic_impulse", "squared_envelope_periodic_impulse"],
        required_inputs=["signal_selection"],
        outputs=["envelope_spectrum"],
        does_not_prove=["fault_location", "fault_severity"],
    )

    @staticmethod
    def _resolve_planet_count(context: SkillExecutionContext, signal) -> int | None:
        try:
            asset = context.repositories["asset_repository"].get(signal.asset_id)
            gear = getattr(asset, "gear_config", None)
            if isinstance(gear, dict):
                value = gear.get("planet_count")
            else:
                value = getattr(gear, "planet_count", None)
            return int(value) if value else None
        except Exception:
            return None

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        squared_flag = bool(parameters.get("squared", False))

        result = envelope_spectrum(data, signal.sampling_rate_hz, parameters.get("low_hz"), parameters.get("high_hz"))

        # squared=True 时重算谱: |env|^2 - mean -> FFT.
        if squared_flag:
            env_arr = np.asarray(result.envelope_signal, dtype=float)
            squared_env = np.square(env_arr)
            spectrum = np.fft.rfft(squared_env - np.mean(squared_env))
            freqs = np.fft.rfftfreq(squared_env.size, d=1.0 / signal.sampling_rate_hz).tolist()
            amps = (np.abs(spectrum) / max(squared_env.size, 1)).tolist()
            artifact_kind = "squared_envelope_spectrum"
            artifact_title = "Squared Envelope Spectrum"
            evidence_type = "squared_envelope_periodic_impulse"
            hypothesis_tag = "squared_envelope_impulse_observed"
            base_confidence = 0.74
            extra_limitation = "Squared envelope amplifies impulses but may introduce spurious sum-frequencies."
        else:
            freqs = result.envelope_spectrum.x_values
            amps = result.envelope_spectrum.y_values
            artifact_kind = "envelope_spectrum"
            artifact_title = "Envelope Spectrum"
            evidence_type = "envelope_periodic_impulse"
            hypothesis_tag = "periodic_impulses_observed"
            base_confidence = 0.75
            extra_limitation = "Envelope peaks may reflect non-gear impulsive sources or poor band selection."

        peak_result = detect_peaks_configured(
            freqs,
            amps,
            self.action_card.name,
            domain="envelope_spectrum",
            overrides=parameters,
        )
        peaks = peak_result.display_peaks
        peak_info = peak_result.info.to_dict()
        # 最佳努力: 理论参照就绪时, 把包络峰确定性地对到运动学边带 (sun_rel_carrier / planet_pass 等),
        # 就地写 matched_reference/relative_error, 免去 LLM 心算"这个峰像哪个频率". 无参照/异常时跳过, 不阻塞.
        # B3: 两遍转速精修 (名义 annotate → 估 δ → scaled 重注), 消化 ±1% 内的标称转速偏差.
        matched_reference_count = 0
        refined_speed_scale = None
        family_summary: list[dict] = []
        try:
            reference = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
            initial_scale = parameters.get("refined_speed_scale")
            refine = annotate_with_speed_refinement(
                peaks,
                reference,
                initial_speed_scale=float(initial_scale) if isinstance(initial_scale, (int, float)) else None,
            )
            refined_speed_scale = refine.get("refined_speed_scale")
            # D1: family_summary 在全谱数组上搜谐波族 (完整性+形态), 不受峰表截断影响.
            planet_count = self._resolve_planet_count(context, signal)
            family_summary = build_family_summary(
                freqs, amps, reference, planet_count, speed_scale=refined_speed_scale
            )
        except Exception:
            matched_reference_count = 0
        # D1: 保留规则 = 前 10 ∪ 全部 matched 峰 (谐波族天然幅值递减, 固定 top-10 会把
        # 2x/3x/N_px 族成员截掉 —— 旧 PoC 的 60.642Hz 排 #19 被丢即此). 上限 40.
        kept_peaks = list(peaks[:10])
        for p in peaks[10:]:
            if p.matched_reference and len(kept_peaks) < 40:
                kept_peaks.append(p)
        matched_reference_count = sum(1 for p in kept_peaks if p.matched_reference)
        observed = {
            "top_peaks": [peak.model_dump() for peak in kept_peaks],
            "selected_band": result.selected_band,
            "squared": squared_flag,
            "matched_reference_count": matched_reference_count,
            "refined_speed_scale": refined_speed_scale,
            "family_summary": family_summary,
            "peak_detection": peak_info,
            # P8-3: 记录选带来源与置信度, 让 evidence_to_hypothesis_mapper 能按"带是否锚定"
            # 给包络证据降权 (此前 observed 不含 band_source, mapper 一律当 unknown 打 0.6).
            "band_source": parameters.get("band_source"),
            "band_confidence": parameters.get("band_confidence"),
            # A1': 规范化选带角色 (impulsive_candidate / gmf_modulation_band / user_band / unanchored),
            # 供 hypothesis_agent 的成员定位门槛与覆盖判定使用. 由 _build_envelope_band_variants 注入.
            "band_role": parameters.get("band_role"),
            # M4: 选带源于 SK 推荐时透传 best_score, 供 mapper 按"带冲击性"对 envelope 支持降权.
            "sk_best_score": parameters.get("sk_best_score"),
        }
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute envelope spectrum")),
            observed,
        )
        peak_table = build_peak_table(analysis, "hz", peaks)
        # 主 artifact: 频域包络谱。调制内容集中低频而数组铺到 Nyquist —— 按能量边界
        # 截绘图范围, 并保证全部保留峰可见 (2026-07-12 报告反馈: 有效内容被压缩到原点)。
        from dsp.artifacts import significant_x_max

        plot_x_max = significant_x_max(freqs, amps)
        kept_max_x = max((float(p.x_value) for p in kept_peaks), default=0.0)
        if plot_x_max is not None and kept_max_x > 0:
            plot_x_max = max(plot_x_max, kept_max_x * 1.3)
        spectrum_artifact = build_plot_artifact(
            analysis, artifact_kind, freqs, amps, "Hz", "Amplitude", artifact_title, x_max=plot_x_max
        )
        # 辅助 artifact: 时域包络曲线 —— 秒轴 + 最大活动处 2s 缩放窗
        # (全时程 240 万点把调制结构压成实心带, 且渲染慢; 窗口只影响绘图, evidence 不动)。
        env_y = result.envelope_signal
        fs_hz = float(signal.sampling_rate_hz)
        window_sec = 2.0
        win_n = int(window_sec * fs_hz)
        if fs_hz > 0 and 0 < win_n < len(env_y):
            center = int(np.argmax(np.abs(np.asarray(env_y))))
            start = max(0, min(center - win_n // 2, len(env_y) - win_n))
            env_slice = env_y[start : start + win_n]
            env_x = [(start + i) / fs_hz for i in range(len(env_slice))]
            env_title = f"Time-Domain Envelope ({window_sec:.0f}s zoom @ max activity)"
        else:
            env_slice = env_y
            env_x = [i / fs_hz for i in range(len(env_y))] if fs_hz > 0 else list(range(len(env_y)))
            env_title = "Time-Domain Envelope"
        envelope_artifact = build_plot_artifact(
            analysis,
            "time_envelope",
            env_x,
            env_slice,
            "s",
            "amplitude",
            env_title,
        )
        evidence = build_evidence(
            context,
            evidence_type,
            self.action_card.name,
            observed,
            hypothesis_tag,
            base_confidence if peaks else min(base_confidence, 0.25),
            self.action_card.does_not_prove,
            [extra_limitation],
            ["Does peak-to-theory matching link the dominant envelope peak to carrier or shaft references?"],
        )
        payload: dict[str, object] = {"envelope_analysis": result.model_dump(mode="json")}
        if squared_flag:
            payload["squared_envelope_spectrum"] = {
                "x_values": freqs,
                "y_values": amps,
                "x_unit": "hz",
                "y_unit": "amplitude",
            }
        return finalize_skill_result(payload, analysis, peak_table, [spectrum_artifact, envelope_artifact], [evidence])
