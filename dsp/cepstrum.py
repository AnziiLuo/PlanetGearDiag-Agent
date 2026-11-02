"""实倒谱（``dsp.cepstrum``）。

倒谱通过 ``IFFT(log|FFT(x)|)`` 把频谱中的边带间隔转换为 quefrency 域的峰，
适合估计"主导边带间隔"。

立场：
- 单位严格区分 —— ``x_unit="sec"``；spacing_hz = 1 / quefrency_sec 的转换由
  ``cepstrum_analysis`` 下游消费方完成；
- ``+1e-12`` 防止 ``log(0)``；上游若发现谱全 0，应在 evidence 中标 warning。
"""
from __future__ import annotations

import numpy as np

from schemas.spectrum_schema import SpectrumResult


def real_cepstrum(signal: np.ndarray, sample_rate_hz: float) -> SpectrumResult:
    """计算实倒谱。

    返回 SpectrumResult，``x_values`` = quefrency（秒），``y_values`` = 倒谱幅值。
    """
    spectrum = np.fft.rfft(signal)
    log_mag = np.log(np.abs(spectrum) + 1e-12)
    cepstrum = np.fft.irfft(log_mag)
    quefrency = np.arange(cepstrum.size, dtype=float) / sample_rate_hz
    return SpectrumResult(
        x_values=quefrency.tolist(),
        y_values=cepstrum.tolist(),
        x_unit="sec",
        y_unit="cepstrum",
        max_value=float(np.max(cepstrum)) if cepstrum.size else 0.0,
        min_value=float(np.min(cepstrum)) if cepstrum.size else 0.0,
    )
