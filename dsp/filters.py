"""阶段 3：dsp 模块的 Butterworth 滤波器（``dsp.filters``）。

与 ``data/preprocessing/filtering.py`` 的区别：

- ``data/preprocessing/filtering.py``：阶段 3 早期实现，单一 ``bandpass_filter``，
  使用 ``filtfilt`` + ``b, a`` 形式；
- ``dsp/filters.py``（本模块）：阶段 3 增强版，提供 bandpass/lowpass/highpass，
  使用 SOS（second-order section）形式 + ``zero_phase`` 选项，更稳定。

阶段 3 立场：
- ``low_hz`` / ``high_hz`` 必须落在 (0, fs/2) 范围内；自动 clip 防越界；
- ``zero_phase=True`` 默认 —— ``sosfiltfilt`` 是双向滤波，相位为零；
- 短信号场景下双向滤波可能不稳定，调用方需要自检 len(signal) > 3*order。
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfilt, sosfiltfilt


def bandpass_filter(
    signal: np.ndarray,
    lowcut_hz: float,
    highcut_hz: float,
    sample_rate_hz: float,
    order: int = 4,
    zero_phase: bool = True,
) -> np.ndarray:
    """Butterworth 带通滤波，使用 SOS 形式更稳定。

    - 截止频率自动归一化到 [0, 1]，并 clip 到 (1e-6, 1 - 1e-6)；
    - ``zero_phase=True`` → ``sosfiltfilt``（双向，零相位）；
    - 否则 ``sosfilt``（单向，因果但有相位延迟）。
    """
    nyq = sample_rate_hz / 2.0
    low = lowcut_hz / nyq
    high = highcut_hz / nyq
    low = float(np.clip(low, 1e-6, 1.0 - 1e-6))
    high = float(np.clip(high, 1e-6, 1.0 - 1e-6))
    if low >= high:
        raise ValueError(f"lowcut_hz ({lowcut_hz}) must be less than highcut_hz ({highcut_hz})")
    sos = butter(order, [low, high], btype="band", output="sos")
    if zero_phase:
        return sosfiltfilt(sos, signal)
    return sosfilt(sos, signal)


def lowpass_filter(
    signal: np.ndarray,
    cutoff_hz: float,
    sample_rate_hz: float,
    order: int = 4,
    zero_phase: bool = True,
) -> np.ndarray:
    """Butterworth 低通滤波。"""
    nyq = sample_rate_hz / 2.0
    cut = float(np.clip(cutoff_hz / nyq, 1e-6, 1.0 - 1e-6))
    sos = butter(order, cut, btype="low", output="sos")
    if zero_phase:
        return sosfiltfilt(sos, signal)
    return sosfilt(sos, signal)


def highpass_filter(
    signal: np.ndarray,
    cutoff_hz: float,
    sample_rate_hz: float,
    order: int = 4,
    zero_phase: bool = True,
) -> np.ndarray:
    """Butterworth 高通滤波。"""
    nyq = sample_rate_hz / 2.0
    cut = float(np.clip(cutoff_hz / nyq, 1e-6, 1.0 - 1e-6))
    sos = butter(order, cut, btype="high", output="sos")
    if zero_phase:
        return sosfiltfilt(sos, signal)
    return sosfilt(sos, signal)
