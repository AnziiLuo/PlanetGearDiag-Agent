"""频谱估计（``dsp.spectral``）。

提供两个核心函数：

1. ``fft_spectrum`` —— 单次 FFT 幅值谱，适合短信号 / 概览；
2. ``welch_psd`` —— Welch 平均周期图法 PSD，更稳健，适合长时长信号。

立场：
- 都不做去趋势 / 加窗以外的预处理，保持纯数值；
- 输出 SpectrumResult 后由上游 skill 决定是否 ``max_freq_hz`` 截断；
- 大数组返回 list（pydantic 序列化），上游再决定是否 artifact 落盘。
"""
from __future__ import annotations

import numpy as np
from scipy.signal import welch

from schemas.spectrum_schema import SpectrumResult


def fft_spectrum(signal: np.ndarray, sample_rate_hz: float, max_freq_hz: float | None = None) -> SpectrumResult:
    """单次 FFT 幅值谱。

    - 使用 ``np.fft.rfft`` 生成单边频谱；
    - 幅值归一化为 ``|X(f)| / N``（不带 1/N 的标准化版）；
    - ``max_freq_hz`` 截断高频，节省后续峰检测时间。
    """
    spectrum = np.fft.rfft(signal)
    freqs = np.fft.rfftfreq(signal.size, d=1.0 / sample_rate_hz)
    amps = np.abs(spectrum) / max(signal.size, 1)
    if max_freq_hz is not None:
        mask = freqs <= max_freq_hz
        freqs = freqs[mask]
        amps = amps[mask]
    return SpectrumResult(
        x_values=freqs.tolist(),
        y_values=amps.tolist(),
        x_unit="hz",
        y_unit="amplitude",
        max_value=float(np.max(amps)) if amps.size else 0.0,
        min_value=float(np.min(amps)) if amps.size else 0.0,
    )


def welch_psd(signal: np.ndarray, sample_rate_hz: float, nperseg: int, overlap: float, max_freq_hz: float | None = None) -> SpectrumResult:
    """Welch 平均周期图法 PSD。

    - ``nperseg`` 决定频率分辨率（``fs / nperseg``）；
    - ``overlap`` ∈ [0, 1)，转换为 ``noverlap = int(nperseg * overlap)``；
    - 比单次 FFT 更稳健，但分辨率更差 —— 边带分析时 nperseg 必须足够长；
    - ``max_freq_hz`` 同样支持高频截断。
    """
    noverlap = int(nperseg * overlap)
    freqs, psd = welch(signal, fs=sample_rate_hz, nperseg=nperseg, noverlap=noverlap)
    if max_freq_hz is not None:
        mask = freqs <= max_freq_hz
        freqs = freqs[mask]
        psd = psd[mask]
    return SpectrumResult(
        x_values=freqs.tolist(),
        y_values=psd.tolist(),
        x_unit="hz",
        y_unit="psd",
        max_value=float(np.max(psd)) if psd.size else 0.0,
        min_value=float(np.min(psd)) if psd.size else 0.0,
    )
