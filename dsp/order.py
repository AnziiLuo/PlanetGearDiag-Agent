"""阶段 3：角域重采样与阶次谱（``dsp.order``）。

阶次域分析的关键：把"等时间采样"转换为"等角度采样"，避免变速场景下 FFT
峰展宽。阶段 3 简化实现：

1. ``angular_resample`` —— 用 rpm 序列积分得到相位，再插值到等相位网格；
2. ``order_spectrum`` —— 对等角度信号做 FFT，频率轴 = 阶次 = 转/转。

阶段 3 立场：
- ``samples_per_revolution`` 默认 256；阶段 4+ 提升到 1024；
- 阶次谱必须显式给出 ``reference_member``，与 Hz 谱不能混用；
- tachometer 质量差时上层 evidence 必须降权。
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import interp1d

from schemas.order_schema import OrderSpectrumResult
from schemas.spectrum_schema import SpectrumResult


def angular_resample(
    signal: np.ndarray,
    rpm_series: np.ndarray,
    sample_rate_hz: float,
    samples_per_revolution: int = 256,
) -> np.ndarray:
    """根据 rpm 序列重采样为等角度信号。

    步骤：
    1. ``speed_hz = rpm / 60``；
    2. 相位 ``phase = 2π * cumsum(speed_hz) / fs``；
    3. 在 ``phase.min()`` → ``phase.max()`` 上等距插值，每转 ``samples_per_revolution`` 个点。
    """
    speed_hz = rpm_series / 60.0
    phase = 2.0 * np.pi * np.cumsum(speed_hz) / sample_rate_hz
    total_revolutions = max((phase.max() - phase.min()) / (2.0 * np.pi), 1.0)
    total_samples = max(int(round(total_revolutions * samples_per_revolution)), samples_per_revolution)
    phase_uniform = np.linspace(phase.min(), phase.max(), total_samples)
    interpolator = interp1d(phase, signal, kind="linear", fill_value="extrapolate")
    return interpolator(phase_uniform)


def order_spectrum(
    resampled_signal: np.ndarray,
    reference_member: str,
    samples_per_revolution: int = 256,
) -> OrderSpectrumResult:
    """对等角度信号做 FFT，返回阶次谱。

    - 横轴 = ``rfftfreq(N, d=1/samples_per_revolution)``，单位 = 阶次（转/转）；
    - 阶次基准由 ``reference_member`` 标识。
    """
    spectrum = np.fft.rfft(resampled_signal)
    orders = np.fft.rfftfreq(resampled_signal.size, d=1.0 / samples_per_revolution)
    amps = np.abs(spectrum) / max(resampled_signal.size, 1)
    return OrderSpectrumResult(
        reference_member=reference_member,
        order_spectrum=SpectrumResult(
            x_values=orders.tolist(),
            y_values=amps.tolist(),
            x_unit="order",
            y_unit="amplitude",
            max_value=float(np.max(amps)) if amps.size else 0.0,
            min_value=float(np.min(amps)) if amps.size else 0.0,
        ),
        resampled_signal=resampled_signal.tolist(),
    )
