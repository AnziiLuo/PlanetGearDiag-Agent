"""循环自相关 / 包络周期性紧凑估计器。

模式说明
--------
两种工作模式，由 ``cyclic_frequency_hz`` 是否传入区分：

A 模式 — envelope autocorrelation（``cyclic_frequency_hz=None``，triage 默认）
    严格说**不是** cyclic autocorrelation，而是 Hilbert 包络的普通时延自相关。
    用于在不知道载波频率时探测信号包络的周期性结构（找重复周期 τ）。
    适合 first-pass 看"有没有调制 / 多大周期"，不能区分载波频率。

B 模式 — true cyclic autocorrelation（指定 ``cyclic_frequency_hz=α``）
    符合 cyclic autocorrelation 数学定义：
        R_x(τ, α) = E[ x(t) · x(t+τ) · cos(2π·α·t) ]
    用于验证"在 cyclic frequency α 上有没有调制时延周期 τ"。需要先验 α
    (例如来自 GMF / shaft 1× / planet pass 等)。

两个模式都用 **FFT 加速**（O(N log N) vs 原朴素 O(N × max_lag)）。
"""
from __future__ import annotations

import numpy as np
from scipy.signal import find_peaks, hilbert


def _next_pow2(n: int) -> int:
    """返回 >= n 的最小 2 的幂，用于 FFT zero-padding 避免循环卷积污染."""
    return 1 << (max(1, n - 1)).bit_length()


def _fft_autocorr_unbiased(x: np.ndarray, max_lag: int) -> np.ndarray:
    """FFT-based autocorrelation, unbiased(divide-by-(N-k)) estimator.

    与原朴素实现 ``mean(x[:-lag] * x[lag:])`` 数值等价（浮点精度内）。
    """
    n = x.size
    fft_n = _next_pow2(2 * n)
    X = np.fft.rfft(x, n=fft_n)
    acf_full = np.fft.irfft(X * np.conj(X), n=fft_n)
    acf = acf_full[: max_lag + 1].real
    # unbiased correction: lag k 对应有效样本数 n - k
    denom = n - np.arange(max_lag + 1, dtype=float)
    denom = np.maximum(denom, 1.0)
    return acf / denom


def _fft_cyclic_corr_unbiased(
    x: np.ndarray, fs: float, alpha_hz: float, max_lag: int
) -> np.ndarray:
    """FFT-based cyclic autocorrelation with carrier α, unbiased estimator.

    R(τ) = (1/(N-τ)) · sum_{t} x[t] · x[t+τ] · cos(2π·α·t/fs)
         = cross-correlation between y[t] := x[t]·cos(2π·α·t/fs) and x[t]，
        以 τ 为正向延迟。
    """
    n = x.size
    t = np.arange(n, dtype=float) / fs
    y = x * np.cos(2.0 * np.pi * alpha_hz * t)
    fft_n = _next_pow2(2 * n)
    Y = np.fft.rfft(y, n=fft_n)
    X = np.fft.rfft(x, n=fft_n)
    # cross-correlation: ccf[τ] = sum_t y[t] · x[t+τ]  ←→  conj(Y) * X
    ccf_full = np.fft.irfft(np.conj(Y) * X, n=fft_n).real
    ccf = ccf_full[: max_lag + 1]
    denom = n - np.arange(max_lag + 1, dtype=float)
    denom = np.maximum(denom, 1.0)
    return ccf / denom


def cyclic_autocorrelation_summary(
    signal: np.ndarray,
    sample_rate_hz: float,
    *,
    max_lag_sec: float = 0.2,
    cyclic_frequency_hz: float | None = None,
) -> dict[str, object]:
    """周期性调制 triage / cyclic autocorrelation summary.

    见模块 docstring 了解 A/B 两种模式语义。本函数是 deterministic 估计器，
    输出 schema 在两种模式下一致，差异只反映在 ``cyclic_frequency_hz`` 字段。
    """
    x = np.asarray(signal, dtype=float)

    if x.size == 0:
        return {
            "max_lag_sec": 0.0,
            "cyclic_frequency_hz": cyclic_frequency_hz,
            "peak_lag_sec": 0.0,
            "peak_cycle_hz": 0.0,
            "peak_correlation": 0.0,
            "lag_preview_sec": [],
            "correlation_preview": [],
            "mode": "envelope_autocorr" if cyclic_frequency_hz is None else "cyclic_autocorr",
        }

    if cyclic_frequency_hz is None:
        # A 模式 — 包络自相关
        x = np.abs(hilbert(x))
        x = x - float(np.mean(x))
    else:
        # B 模式 — 信号去均值后做带载波的 cyclic autocorr
        x = x - float(np.mean(x))

    max_lag = max(1, min(int(max_lag_sec * sample_rate_hz), max(x.size - 1, 1)))

    if cyclic_frequency_hz is None:
        # A 模式：full autocorrelation (lag 0..max_lag)
        acf_full = _fft_autocorr_unbiased(x, max_lag)
        values = acf_full[1:]  # 跳过 lag=0（恒为 var(x)）保持原行为
    else:
        ccf = _fft_cyclic_corr_unbiased(x, sample_rate_hz, float(cyclic_frequency_hz), max_lag)
        values = ccf[1:]

    lags = np.arange(1, max_lag + 1)

    if values.size and np.max(np.abs(values)) > 0:
        norm = values / (np.max(np.abs(values)) + 1e-12)
    else:
        norm = values

    # peak 检测：A 模式找正峰；B 模式找 |max|
    if norm.size == 0:
        peak_idx = 0
    elif cyclic_frequency_hz is None:
        peaks, _ = find_peaks(norm, height=max(0.2, 0.5 * float(np.max(norm))))
        if peaks.size:
            peak_idx = int(peaks[0])
        else:
            min_lag = max(1, int(0.002 * sample_rate_hz))
            search = norm.copy()
            search[: min(min_lag, search.size)] = 0.0
            peak_idx = int(np.argmax(search))
    else:
        min_lag = max(1, int(0.002 * sample_rate_hz))
        search = np.abs(norm.copy())
        search[: min(min_lag, search.size)] = 0.0
        peak_idx = int(np.argmax(search))

    peak_lag_sec = float(lags[peak_idx] / sample_rate_hz) if norm.size else 0.0
    peak_cycle_hz = float(1.0 / peak_lag_sec) if peak_lag_sec > 0 else 0.0

    return {
        "max_lag_sec": float(max_lag / sample_rate_hz),
        "cyclic_frequency_hz": cyclic_frequency_hz,
        "peak_lag_sec": peak_lag_sec,
        "peak_cycle_hz": peak_cycle_hz,
        "peak_correlation": float(norm[peak_idx]) if norm.size else 0.0,
        "lag_preview_sec": (lags[:200] / sample_rate_hz).round(8).tolist(),
        "correlation_preview": norm[:200].round(8).tolist(),
        "mode": "envelope_autocorr" if cyclic_frequency_hz is None else "cyclic_autocorr",
    }
