"""简化版谱峭度（``dsp.spectral_kurtosis``）。

完整定义：``SK(f) = E[|S(t,f)|^4] / E[|S(t,f)|^2]^2 - 2``，
其中 ``S(t,f)`` 是短时傅里叶变换；阶段 3 取简化版，便于快速搜索冲击共振带。

立场：
- 谱峭度仅作"选带候选"，不能直接当故障证据；
- ``best_center_hz`` 是 SK 最大处对应的频率；
- ``best_band_low/high_hz`` 是基于 ``fs/nperseg`` 估计的窄带；阶段 4+ 的
  ``fast_kurtogram`` 会做多尺度搜索。

PR (envelope refactor P0): 原实现漏减常数 2, ``best_score`` 数值飙到 4000+
量级 — 远超文献 "强冲击 >100" 的经验阈值, 无法横向比较, 也让 LLM 在
prompt 里看到的数值失去物理含义. 现已修复, 数值回归 [0, ~50] 区间
(白噪声 ≈ 0, 强冲击 >5). 合成验证: ``tests/unit/test_spectral_kurtosis_antoni.py``.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import stft


def _best_interior_bin(kurtosis: np.ndarray) -> int:
    """SK 最大 bin, 排除 DC 与 Nyquist 边缘 bin。

    STFT 首尾 bin 是实数半带 (无共轭对), 其四阶统计常态性发飙 —— 实测多层
    best_center 反复落在 10000.0Hz (=Nyquist) 的伪影即此。且边缘 bin 的
    center±bw 带会越过 [0, Nyquist], 下游 envelope 参数校验直接拒绝
    (2026-07-15 固定链第 5 步 params_validation_failed 事故)。
    bin 数 <3 时退回全局 argmax (无内部 bin 可选)。
    """
    if kurtosis.size >= 3:
        interior = kurtosis[1:-1]
        return int(np.argmax(interior)) + 1
    return int(np.argmax(kurtosis)) if kurtosis.size else 0


def spectral_kurtosis(signal: np.ndarray, sample_rate_hz: float, nperseg: int = 1024) -> dict[str, float]:
    """计算 Antoni 简化版谱峭度并返回最佳冲击频带。

    返回字段：
    - ``best_center_hz``：SK 最大处对应的频率（排除 DC/Nyquist 边缘 bin）；
    - ``best_band_low_hz`` / ``best_band_high_hz``：以 ``fs/nperseg`` 为半宽的窄带，
      已 clamp 到 [0, Nyquist]；
    - ``best_score``：SK 最大值（已减常数 2 的 Antoni 零基线），白噪声 SK 理论值 ≈ 0，
      强冲击 > 5 量级。
    """
    freqs, _, zxx = stft(signal, fs=sample_rate_hz, nperseg=nperseg)
    power = np.abs(zxx) ** 2  # |X(t,f)|^2
    # Antoni 1985/2006 SK: M4/M2^2 - 2, 其中
    #   M2(f) = E[|X(t,f)|^2]   = power 沿时间轴均值
    #   M4(f) = E[|X(t,f)|^4]   = power^2 沿时间轴均值
    # 复高斯白噪声 M4 = 2*M2^2 → SK = 0; 强冲击拉高 M4 → SK > 0.
    m2 = np.mean(power, axis=1) + 1e-12
    m4 = np.mean(power**2, axis=1)
    kurtosis = m4 / (m2**2) - 2.0
    best_idx = _best_interior_bin(kurtosis)
    best_freq = float(freqs[best_idx]) if freqs.size else 0.0
    bandwidth = sample_rate_hz / max(nperseg, 1)
    nyquist = sample_rate_hz / 2.0
    return {
        "best_center_hz": best_freq,
        "best_band_low_hz": max(best_freq - bandwidth, 0.0),
        "best_band_high_hz": min(best_freq + bandwidth, nyquist),
        "best_score": float(kurtosis[best_idx]) if kurtosis.size else 0.0,
    }
