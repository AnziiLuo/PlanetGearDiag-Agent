"""包络与包络谱（``dsp.envelope``）。

实现思路：
1. 在用户指定频带内带通滤波；
2. Hilbert 变换得到解析信号 → 取模 = 包络；
3. 对包络做去均值 + FFT → 包络谱。

立场：
- 包络谱必须有 band。``low_hz/high_hz`` 缺失时退化为对原始信号取包络（仅作概览）；
- ``selected_band`` 必须显式记录；为空表示未选带；
- 包络谱峰需要 peak_to_theory_matcher 二次匹配才能与故障假设挂钩。
"""
from __future__ import annotations

import numpy as np
from scipy.signal import hilbert

from dsp.filters import bandpass_filter
from schemas.envelope_schema import EnvelopeAnalysisResult
from schemas.spectrum_schema import SpectrumResult


def hilbert_envelope(signal: np.ndarray) -> np.ndarray:
    """Hilbert 变换后取模 → 解析信号包络。"""
    analytic = hilbert(signal)
    return np.abs(analytic)


def envelope_spectrum(
    signal: np.ndarray,
    sample_rate_hz: float,
    low_hz: float | None = None,
    high_hz: float | None = None,
) -> EnvelopeAnalysisResult:
    """带通 → Hilbert 包络 → FFT。

    - ``low_hz``/``high_hz`` 都给出时才做带通；缺一个就跳过滤波，仅取包络；
    - 包络去均值后做 ``np.fft.rfft``，避免直流分量主导。
    """
    filtered = signal
    selected_band: list[float] = []
    if low_hz is not None and high_hz is not None:
        filtered = bandpass_filter(signal, low_hz, high_hz, sample_rate_hz)
        selected_band = [low_hz, high_hz]
    env = hilbert_envelope(filtered)
    # 去均值：避免包络的直流分量主导谱
    env_demeaned = env - np.mean(env)
    spectrum = np.fft.rfft(env_demeaned)
    freqs = np.fft.rfftfreq(env.size, d=1.0 / sample_rate_hz)
    amps = np.abs(spectrum) / max(env.size, 1)
    return EnvelopeAnalysisResult(
        envelope_signal=env.tolist(),
        envelope_spectrum=SpectrumResult(
            x_values=freqs.tolist(),
            y_values=amps.tolist(),
            x_unit="hz",
            y_unit="amplitude",
            max_value=float(np.max(amps)) if amps.size else 0.0,
            min_value=float(np.min(amps)) if amps.size else 0.0,
        ),
        selected_band=selected_band,
    )
