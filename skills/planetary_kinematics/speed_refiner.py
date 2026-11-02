"""skill ``speed_refiner``: 转速精修 (PoC改进建议 B3)。

全链路以标称转速为真值时, +0.1~0.2% 的实际偏差在 5×GMF (~1290Hz) 造成
~1.6Hz 偏移 —— 超过边带间距容差, 旧 PoC 因此把 527.34Hz 峰当"未解释能量"
并自我怀疑"转速可能偏 2%"。本 skill 在 session 早期 (kurtogram 之后、第一次
envelope 匹配之前) 一次性估计 δ; SignalAgent 检测到输出后写回 blackboard
(``theoretical_reference_summary.refined_speed_scale``), 后续所有参照生成乘以 δ。

估计策略 (两级):
1. 主: 高分辨率 PSD 在每个 l×GMF 理论值 ±2% 窗口找主峰 → δ_l 中位数
   (2^18 点 @20kHz 的相对精度 ~4e-5 @7×GMF, 足够消化 1e-3 级偏差);
2. 备: GMF 网格无强线时, 包络谱在 fc 理论值 ±2% 窗口找主峰
   (fc 低频 → 精度受 bin 限制, quality=weak)。
"""
from __future__ import annotations

import numpy as np
from scipy.signal import hilbert

from dsp.spectral import welch_psd
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_evidence,
    finalize_skill_result,
    load_selected_signal,
)

_WINDOW_REL = 0.02  # ±2% 搜索窗 (建议原文)
_MIN_PROMINENCE_RATIO = 5.0  # 窗内主峰须 ≥ 5×窗内中位幅值, 否则视为无强线


def _window_peak(freqs: np.ndarray, amps: np.ndarray, center_hz: float) -> tuple[float, float] | None:
    """在 center±2% 窗口内找主峰; 无显著峰返回 None。"""
    lo, hi = center_hz * (1.0 - _WINDOW_REL), center_hz * (1.0 + _WINDOW_REL)
    mask = (freqs >= lo) & (freqs <= hi)
    if not np.any(mask):
        return None
    window_amps = amps[mask]
    floor = float(np.median(window_amps))
    idx = int(np.argmax(window_amps))
    peak_amp = float(window_amps[idx])
    if floor <= 0 or peak_amp < _MIN_PROMINENCE_RATIO * floor:
        return None
    return float(freqs[mask][idx]), peak_amp


class SpeedRefinerSkill(BaseSkill):
    action_card = SkillActionCard(
        name="speed_refiner",
        description="Estimate the actual-vs-nominal speed scale from strong spectral lines near the l*GMF grid (envelope fc fallback) and publish refined_speed_scale for all downstream reference generation.",
        diagnostic_intents=["refine_speed_reference"],
        evidence_targets=["speed_refinement"],
        required_inputs=["signal_selection"],
        outputs=["refined_speed_scale"],
        does_not_prove=["fault_location", "fault_severity"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        reference = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
        if reference is None:
            raise ValueError("theoretical reference is required")
        fs = float(signal.sampling_rate_hz)
        gmf = float(getattr(reference.mesh_frequency, "value_hz", 0.0) or 0.0)
        carrier = next(
            (float(c.value_hz) for c in reference.sideband_candidates if c.name == "carrier_frequency" and c.value_hz),
            None,
        )
        if gmf <= 0:
            raise ValueError("mesh frequency is required for speed refinement")

        nperseg = min(len(data), 2 ** 18)
        spectrum = welch_psd(data, fs, nperseg=nperseg, overlap=0.5, max_freq_hz=None)
        freqs = np.asarray(spectrum.x_values, dtype=float)
        amps = np.asarray(spectrum.y_values, dtype=float)
        bin_hz = float(freqs[1] - freqs[0]) if freqs.size > 1 else fs / max(nperseg, 1)

        nyquist = fs / 2.0
        l_max = min(int(nyquist / gmf), 12)
        per_center: list[dict[str, object]] = []
        deltas: list[float] = []
        for l in range(1, max(l_max, 0) + 1):
            center = l * gmf
            hit = _window_peak(freqs, amps, center)
            if hit is None:
                continue
            peak_hz, peak_amp = hit
            delta = peak_hz / center - 1.0
            deltas.append(delta)
            per_center.append(
                {
                    "l": l,
                    "theory_hz": round(center, 4),
                    "peak_hz": round(peak_hz, 4),
                    "delta_percent": round(delta * 100.0, 4),
                    "amplitude": peak_amp,
                }
            )

        estimator = None
        refined_speed_scale = None
        quality = "weak"
        if len(deltas) >= 2:
            delta = float(np.median(deltas))
            if abs(delta) <= _WINDOW_REL:
                refined_speed_scale = round(1.0 + delta, 6)
                estimator = "gmf_grid"
                quality = "ok" if len(deltas) >= 3 else "limited"
        if refined_speed_scale is None and carrier and carrier > 0:
            # 备用: 包络谱 fc±2% 窗口主峰 (建议原文路径; 低频 bin 精度有限)。
            env = np.abs(hilbert(data - float(np.mean(data))))
            env -= float(np.mean(env))
            env_spec = welch_psd(env, fs, nperseg=min(len(env), 2 ** 18), overlap=0.5, max_freq_hz=min(50.0 * carrier, nyquist))
            hit = _window_peak(np.asarray(env_spec.x_values, dtype=float), np.asarray(env_spec.y_values, dtype=float), carrier)
            if hit is not None:
                delta = hit[0] / carrier - 1.0
                if abs(delta) <= _WINDOW_REL:
                    refined_speed_scale = round(1.0 + delta, 6)
                    estimator = "envelope_fc"
                    quality = "weak"

        observed: dict[str, object] = {
            "refined_speed_scale": refined_speed_scale,
            "delta_percent": round((refined_speed_scale - 1.0) * 100.0, 4) if refined_speed_scale else None,
            "estimator": estimator,
            "quality": quality if refined_speed_scale else "none",
            "per_center": per_center,
            "nperseg": nperseg,
            "frequency_resolution_hz": bin_hz,
            "gmf_hz": round(gmf, 4),
        }
        limitations = [
            "±2% search window assumes the gear config (teeth counts, nominal speed) is roughly correct.",
        ]
        if refined_speed_scale is None:
            limitations.append("No strong line found near the l*GMF grid or fc window; nominal speed retained (scale=1).")
        elif estimator == "envelope_fc":
            limitations.append("Estimated from the low-frequency fc envelope line; precision limited by bin width.")

        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Refine nominal speed against measured spectral lines")),
            observed,
        )
        evidence = build_evidence(
            context,
            "speed_refinement",
            self.action_card.name,
            observed,
            "speed_reference_consistent",
            0.4 if refined_speed_scale else 0.2,
            self.action_card.does_not_prove,
            limitations,
            ["Do reference-matched peaks land within tolerance after applying the refined speed scale?"],
        )
        return finalize_skill_result(
            {"refined_speed_scale": refined_speed_scale, "speed_refinement": observed},
            analysis,
            None,
            [],
            [evidence],
        )
