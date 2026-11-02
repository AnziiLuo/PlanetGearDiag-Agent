"""Conservative envelope-domain enhancement helpers.

These routines are engineering approximations of advanced methods that are
useful for tool selection and evidence generation. They report enhancement and
periodicity metrics, but they deliberately avoid making fault-location claims.

Skill 层下架记录 (envelope refactor P3, 方案 D, 2026-05-25):
- ``skills/envelope/mckd.py`` 与 ``skills/envelope/momeda.py`` 已删除.
- 实测 5/22-5/24 9 份 PoC 报告里 0 次被 LLM 选用 + 名字声称 MCKD/MOMEDA 实际仅是
  proxy metric, 误导风险大于价值.
- 底层 ``mckd_enhancement_summary`` / ``momeda_enhancement_summary``
  函数保留 3 个月观察期 (至 2026-08-25), 期间若未发现外部使用即整体删除.
- 重新接入 skill 层前需先确认: (a) 升级为真正的 MCKD/MOMEDA 算法,
  或 (b) 把名字改为诚实的 ``periodic_impulse_proxy_*`` 类.
"""
from __future__ import annotations

from typing import Iterable

import numpy as np
from scipy.signal import find_peaks, hilbert

from dsp.filters import bandpass_filter
from dsp.spectral_kurtosis import spectral_kurtosis
from dsp.statistics import statistical_features


def _as_1d(data: np.ndarray | Iterable[float]) -> np.ndarray:
    arr = np.asarray(data, dtype=float)
    if arr.ndim == 0:
        return arr.reshape(1)
    if arr.ndim == 1:
        return np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    return np.nan_to_num(arr.reshape(arr.shape[0], -1).mean(axis=1), nan=0.0, posinf=0.0, neginf=0.0)


def _safe_bandpass(signal: np.ndarray, sample_rate_hz: float, low_hz: float, high_hz: float) -> np.ndarray:
    nyquist = max(float(sample_rate_hz) / 2.0, 1.0)
    low = max(float(low_hz), 1e-6)
    high = min(float(high_hz), nyquist * 0.95)
    if not (0.0 < low < high < nyquist) or signal.size < 32:
        return signal
    try:
        return bandpass_filter(signal, low, high, sample_rate_hz)
    except ValueError:
        return signal


def _kurtosis(signal: np.ndarray) -> float:
    return float(statistical_features(signal)["kurtosis"])


def _top_spectrum_peaks(freqs: np.ndarray, amps: np.ndarray, min_hz: float, max_hz: float, limit: int = 5) -> list[dict[str, float]]:
    if freqs.size == 0 or amps.size == 0:
        return []
    mask = (freqs >= min_hz) & (freqs <= max_hz)
    if not np.any(mask):
        return []
    sub_freqs = freqs[mask]
    sub_amps = amps[mask]
    prominence = float(np.max(sub_amps) * 0.05) if sub_amps.size else 0.0
    peak_indices, properties = find_peaks(sub_amps, prominence=prominence)
    if peak_indices.size == 0 and sub_amps.size:
        peak_indices = np.asarray([int(np.argmax(sub_amps))])
        prominences = np.asarray([float(sub_amps[int(peak_indices[0])])])
    else:
        prominences = properties.get("prominences", np.zeros_like(peak_indices, dtype=float))
    peaks = [
        {
            "frequency_hz": float(sub_freqs[int(idx)]),
            "amplitude": float(sub_amps[int(idx)]),
            "prominence": float(prominence_value),
        }
        for idx, prominence_value in zip(peak_indices, prominences)
    ]
    peaks.sort(key=lambda item: item["amplitude"], reverse=True)
    return peaks[:limit]


def _envelope_spectrum(signal: np.ndarray, sample_rate_hz: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    envelope = np.abs(hilbert(signal))
    demeaned = envelope - float(np.mean(envelope))
    spectrum = np.fft.rfft(demeaned)
    freqs = np.fft.rfftfreq(envelope.size, d=1.0 / max(float(sample_rate_hz), 1.0))
    amps = np.abs(spectrum) / max(envelope.size, 1)
    return envelope, freqs, amps


def estimate_period_samples(
    signal: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    min_hz: float = 1.0,
    max_hz: float | None = None,
) -> int | None:
    """Estimate a periodic impulse lag from the envelope autocorrelation."""
    x = _as_1d(signal)
    if x.size < 16:
        return None
    fs = max(float(sample_rate_hz), 1.0)
    max_freq = min(float(max_hz) if max_hz is not None else fs / 4.0, fs / 2.0)
    min_freq = max(float(min_hz), fs / max(x.size, 1))
    min_lag = max(int(fs / max_freq), 1)
    max_lag = min(int(fs / min_freq), x.size // 2)
    if max_lag <= min_lag:
        return None
    envelope = np.abs(hilbert(x))
    envelope = envelope - float(np.mean(envelope))
    corr = np.correlate(envelope, envelope, mode="full")[x.size - 1 :]
    corr = corr / (float(corr[0]) + 1e-12)
    search = corr[min_lag:max_lag]
    if search.size == 0:
        return None
    peak_indices, properties = find_peaks(search, prominence=max(float(np.max(search)) * 0.1, 1e-9))
    if peak_indices.size:
        prominences = properties.get("prominences", np.zeros_like(peak_indices, dtype=float))
        best = int(peak_indices[int(np.argmax(prominences))] + min_lag)
    else:
        best = int(np.argmax(search) + min_lag)
    return best if best > 0 else None


def correlated_kurtosis(signal: np.ndarray | Iterable[float], period_samples: int, shift_count: int = 2) -> float:
    """A bounded periodic-impulse score inspired by correlated kurtosis."""
    x = _as_1d(signal)
    period = int(period_samples)
    shifts = max(int(shift_count), 1)
    span = shifts * period
    if period <= 0 or x.size <= span + 1:
        return 0.0
    usable = x.size - span
    aligned = [np.abs(x[shift * period : shift * period + usable]) for shift in range(shifts + 1)]
    product = np.prod(np.vstack(aligned), axis=0)
    rms = float(np.sqrt(np.mean(np.square(x)))) + 1e-12
    score = float(np.mean(product) / (rms ** (shifts + 1)))
    return max(score, 0.0)


def _periodic_comb_enhance(signal: np.ndarray, period_samples: int, shift_count: int = 2) -> np.ndarray:
    period = int(period_samples)
    if period <= 0 or signal.size <= period:
        return signal.copy()
    enhanced = signal.astype(float).copy()
    weights = np.ones(signal.size, dtype=float)
    for shift in range(1, max(int(shift_count), 1) + 1):
        lag = shift * period
        if lag >= signal.size:
            break
        weight = 1.0 / (shift + 1.0)
        enhanced[lag:] += weight * signal[:-lag]
        weights[lag:] += weight
        enhanced[:-lag] += weight * signal[lag:]
        weights[:-lag] += weight
    return enhanced / np.maximum(weights, 1e-12)


def resonance_demodulation_summary(
    signal: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    low_hz: float | None = None,
    high_hz: float | None = None,
    nperseg: int = 1024,
    min_modulation_hz: float = 1.0,
    max_modulation_hz: float | None = None,
) -> dict[str, object]:
    """Band-pass a resonance candidate and summarize its envelope spectrum."""
    x = _as_1d(signal)
    fs = max(float(sample_rate_hz), 1.0)
    if low_hz is None or high_hz is None:
        band = spectral_kurtosis(x, fs, nperseg=max(int(nperseg), 64))
        low = float(band["best_band_low_hz"])
        high = float(band["best_band_high_hz"])
        band_source = "spectral_kurtosis"
        band_score = float(band["best_score"])
    else:
        low = float(low_hz)
        high = float(high_hz)
        band_source = "user_input"
        band_score = 0.0
    filtered = _safe_bandpass(x, fs, low, high)
    envelope, freqs, amps = _envelope_spectrum(filtered, fs)
    max_mod = min(float(max_modulation_hz) if max_modulation_hz is not None else fs / 4.0, fs / 2.0)
    peaks = _top_spectrum_peaks(freqs, amps, float(min_modulation_hz), max_mod)
    dominant = peaks[0] if peaks else {"frequency_hz": 0.0, "amplitude": 0.0, "prominence": 0.0}
    mask = (freqs >= float(min_modulation_hz)) & (freqs <= max_mod)
    median_floor = float(np.median(amps[mask])) if np.any(mask) else 0.0
    input_energy = float(np.mean(np.square(x))) + 1e-12
    filtered_energy = float(np.mean(np.square(filtered)))
    return {
        "selected_band": [float(low), float(high)],
        "band_source": band_source,
        "band_score": band_score,
        "dominant_modulation_hz": float(dominant["frequency_hz"]),
        "dominant_peak_amplitude": float(dominant["amplitude"]),
        "peak_to_median_ratio": float(dominant["amplitude"] / (median_floor + 1e-12)),
        "filtered_energy_ratio": float(filtered_energy / input_energy),
        "envelope_rms": float(np.sqrt(np.mean(np.square(envelope)))) if envelope.size else 0.0,
        "top_peaks": peaks,
        "spectrum": {"x_values": freqs.tolist(), "y_values": amps.tolist()},
    }


def mckd_enhancement_summary(
    signal: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    period_hz: float | None = None,
    period_samples: int | None = None,
    shift_count: int = 2,
    min_period_hz: float = 1.0,
    max_period_hz: float | None = None,
) -> dict[str, object]:
    """Enhance periodic impulses with a period-synchronous comb approximation."""
    x = _as_1d(signal)
    fs = max(float(sample_rate_hz), 1.0)
    if period_samples is not None:
        period = int(period_samples)
        period_source = "user_period_samples"
    elif period_hz is not None and float(period_hz) > 0.0:
        period = max(int(round(fs / float(period_hz))), 1)
        period_source = "user_period_hz"
    else:
        estimated = estimate_period_samples(x, fs, min_hz=min_period_hz, max_hz=max_period_hz)
        period = int(estimated) if estimated is not None else 0
        period_source = "envelope_autocorrelation" if estimated is not None else "unavailable"
    enhanced = _periodic_comb_enhance(x, period, shift_count=shift_count) if period > 0 else x.copy()
    input_ck = correlated_kurtosis(x, period, shift_count=shift_count) if period > 0 else 0.0
    output_ck = correlated_kurtosis(enhanced, period, shift_count=shift_count) if period > 0 else 0.0
    input_kurtosis = _kurtosis(x)
    output_kurtosis = _kurtosis(enhanced)
    improvement = float(output_ck / (input_ck + 1e-12)) if input_ck > 0 else 0.0
    return {
        "period_samples": int(period),
        "period_hz": float(fs / period) if period > 0 else 0.0,
        "period_source": period_source,
        "shift_count": int(shift_count),
        "input_correlated_kurtosis": float(input_ck),
        "output_correlated_kurtosis": float(output_ck),
        "correlated_kurtosis_improvement": improvement,
        "input_kurtosis": input_kurtosis,
        "output_kurtosis": output_kurtosis,
        "enhancement_rms_ratio": float(np.sqrt(np.mean(np.square(enhanced))) / (np.sqrt(np.mean(np.square(x))) + 1e-12)),
    }


def momeda_enhancement_summary(
    signal: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    period_hz: float | None = None,
    period_samples: int | None = None,
    target_width_samples: int | None = None,
    min_period_hz: float = 1.0,
    max_period_hz: float | None = None,
) -> dict[str, object]:
    """Summarize a MOMEDA-style periodic target projection."""
    x = _as_1d(signal)
    fs = max(float(sample_rate_hz), 1.0)
    if period_samples is not None:
        period = int(period_samples)
        period_source = "user_period_samples"
    elif period_hz is not None and float(period_hz) > 0.0:
        period = max(int(round(fs / float(period_hz))), 1)
        period_source = "user_period_hz"
    else:
        estimated = estimate_period_samples(x, fs, min_hz=min_period_hz, max_hz=max_period_hz)
        period = int(estimated) if estimated is not None else 0
        period_source = "envelope_autocorrelation" if estimated is not None else "unavailable"
    if period <= 0 or x.size <= period:
        return {
            "period_samples": int(period),
            "period_hz": float(fs / period) if period > 0 else 0.0,
            "period_source": period_source,
            "target_impulse_count": 0,
            "target_phase_samples": 0,
            "target_contrast": 0.0,
            "input_kurtosis": _kurtosis(x),
            "output_kurtosis": _kurtosis(x),
            "projection_energy_ratio": 1.0,
        }
    envelope = np.abs(hilbert(x))
    phase_sum = np.zeros(period, dtype=float)
    phase_count = np.zeros(period, dtype=float)
    indices = np.arange(x.size)
    np.add.at(phase_sum, indices % period, envelope)
    np.add.at(phase_count, indices % period, 1.0)
    phase_mean = phase_sum / np.maximum(phase_count, 1.0)
    phase = int(np.argmax(phase_mean))
    contrast = float(np.max(phase_mean) / (np.median(phase_mean) + 1e-12))
    width = int(target_width_samples) if target_width_samples is not None else max(int(round(period * 0.03)), 1)
    mask = np.zeros(x.size, dtype=bool)
    target_indices = np.arange(phase, x.size, period)
    for idx in target_indices:
        start = max(int(idx) - width, 0)
        end = min(int(idx) + width + 1, x.size)
        mask[start:end] = True
    enhanced = np.where(mask, x, 0.2 * x)
    input_energy = float(np.mean(np.square(x))) + 1e-12
    output_energy = float(np.mean(np.square(enhanced)))
    return {
        "period_samples": int(period),
        "period_hz": float(fs / period),
        "period_source": period_source,
        "target_impulse_count": int(target_indices.size),
        "target_phase_samples": phase,
        "target_width_samples": width,
        "target_contrast": contrast,
        "input_kurtosis": _kurtosis(x),
        "output_kurtosis": _kurtosis(enhanced),
        "projection_energy_ratio": float(output_energy / input_energy),
    }
