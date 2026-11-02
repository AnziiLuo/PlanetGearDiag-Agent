"""Order tracking and planetary TSA helpers.

The implementations here are intentionally conservative engineering
approximations. They expose speed/reference quality and enhancement metrics so
agent reasoning can decide whether follow-up evidence is needed.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np


def _as_1d(data: np.ndarray | Iterable[float]) -> np.ndarray:
    arr = np.asarray(data, dtype=float)
    if arr.ndim == 0:
        return arr.reshape(1)
    if arr.ndim == 1:
        return np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    return np.nan_to_num(arr.reshape(arr.shape[0], -1).mean(axis=1), nan=0.0, posinf=0.0, neginf=0.0)


def _match_length(values: np.ndarray | Iterable[float], target_size: int) -> np.ndarray:
    arr = _as_1d(values)
    if target_size <= 0:
        return np.asarray([], dtype=float)
    if arr.size == target_size:
        return arr
    if arr.size == 0:
        return np.zeros(target_size, dtype=float)
    if arr.size == 1:
        return np.full(target_size, float(arr[0]), dtype=float)
    return np.interp(np.linspace(0, arr.size - 1, target_size), np.arange(arr.size), arr)


def _window_starts(size: int, window_size: int, step_size: int) -> list[int]:
    if size <= 0:
        return []
    if size <= window_size:
        return [0]
    return list(range(0, size - window_size + 1, max(step_size, 1)))


def _fft_amplitude(chunk: np.ndarray, sample_rate_hz: float) -> tuple[np.ndarray, np.ndarray]:
    if chunk.size == 0:
        return np.asarray([], dtype=float), np.asarray([], dtype=float)
    centered = chunk - float(np.mean(chunk))
    window = np.hanning(centered.size) if centered.size > 2 else np.ones(centered.size)
    spectrum = np.fft.rfft(centered * window)
    freqs = np.fft.rfftfreq(centered.size, d=1.0 / max(float(sample_rate_hz), 1.0))
    scale = max(float(np.sum(window)), 1.0)
    amps = 2.0 * np.abs(spectrum) / scale
    return freqs, amps


def _format_order(order: float) -> str:
    return f"{float(order):g}"


def phase_from_rpm(rpm_series: np.ndarray | Iterable[float], sample_rate_hz: float, target_order: float = 1.0) -> np.ndarray:
    """Integrate rpm into radians for a target order."""
    rpm = _as_1d(rpm_series)
    speed_hz = rpm / 60.0
    return 2.0 * np.pi * float(target_order) * np.cumsum(speed_hz) / max(float(sample_rate_hz), 1.0)


def computed_order_tracking_summary(
    signal: np.ndarray | Iterable[float],
    rpm_series: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    target_orders: Sequence[float] = (1.0,),
    window_sec: float = 0.5,
    overlap: float = 0.5,
) -> dict[str, object]:
    """Track order amplitudes by evaluating FFT bins at order * speed."""
    x = _as_1d(signal)
    fs = max(float(sample_rate_hz), 1.0)
    rpm = _match_length(rpm_series, x.size)
    if x.size == 0:
        return {
            "time_sec": [],
            "speed_hz": [],
            "order_tracks": {},
            "order_statistics": {},
            "tracking_quality": "insufficient",
        }
    window_size = min(max(int(fs * max(float(window_sec), 1.0 / fs)), 32), x.size)
    overlap_clamped = min(max(float(overlap), 0.0), 0.9)
    step_size = max(int(window_size * (1.0 - overlap_clamped)), 1)
    starts = _window_starts(x.size, window_size, step_size)
    orders = [float(order) for order in target_orders] or [1.0]
    tracks = {_format_order(order): [] for order in orders}
    times: list[float] = []
    speeds: list[float] = []
    for start in starts:
        end = min(start + window_size, x.size)
        chunk = x[start:end]
        rpm_chunk = rpm[start:end]
        speed_hz = float(np.mean(np.abs(rpm_chunk)) / 60.0) if rpm_chunk.size else 0.0
        freqs, amps = _fft_amplitude(chunk, fs)
        times.append(float((start + chunk.size / 2.0) / fs))
        speeds.append(speed_hz)
        for order in orders:
            target_hz = abs(order) * speed_hz
            if freqs.size == 0 or target_hz <= 0.0:
                amplitude = 0.0
            else:
                amplitude = float(amps[int(np.argmin(np.abs(freqs - target_hz)))])
            tracks[_format_order(order)].append(amplitude)
    stats: dict[str, dict[str, float]] = {}
    for key, values in tracks.items():
        arr = np.asarray(values, dtype=float)
        stats[key] = {
            "mean_amplitude": float(np.mean(arr)) if arr.size else 0.0,
            "max_amplitude": float(np.max(arr)) if arr.size else 0.0,
            "std_amplitude": float(np.std(arr)) if arr.size else 0.0,
        }
    speed_arr = np.asarray(speeds, dtype=float)
    mean_speed = float(np.mean(speed_arr)) if speed_arr.size else 0.0
    speed_cv = float(np.std(speed_arr) / (abs(mean_speed) + 1e-12)) if speed_arr.size else 0.0
    if not starts or mean_speed <= 0.0:
        quality = "insufficient"
    elif speed_cv < 0.02:
        quality = "stable_speed"
    elif speed_cv < 0.15:
        quality = "variable_speed_tracked"
    else:
        quality = "high_speed_variation"
    return {
        "time_sec": times,
        "speed_hz": speeds,
        "speed_range_hz": [float(np.min(speed_arr)), float(np.max(speed_arr))] if speed_arr.size else [0.0, 0.0],
        "speed_cv": speed_cv,
        "target_orders": orders,
        "order_tracks": tracks,
        "order_statistics": stats,
        "window_size": int(window_size),
        "step_size": int(step_size),
        "tracking_quality": quality,
    }


def tacholess_order_tracking_summary(
    signal: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    min_hz: float = 1.0,
    max_hz: float | None = None,
    reference_order: float = 1.0,
    window_sec: float = 0.5,
    overlap: float = 0.75,
) -> dict[str, object]:
    """Estimate a speed curve from the strongest spectral ridge."""
    x = _as_1d(signal)
    fs = max(float(sample_rate_hz), 1.0)
    if x.size == 0:
        return {"time_sec": [], "rpm_curve": [], "estimated_speed_confidence": 0.0, "ridge_frequency_hz": []}
    high = min(float(max_hz) if max_hz is not None else fs / 3.0, fs / 2.0)
    low = max(float(min_hz), fs / max(x.size, 1))
    window_size = min(max(int(fs * max(float(window_sec), 1.0 / fs)), 64), x.size)
    step_size = max(int(window_size * (1.0 - min(max(float(overlap), 0.0), 0.9))), 1)
    times: list[float] = []
    freqs_out: list[float] = []
    prominence_ratios: list[float] = []
    for start in _window_starts(x.size, window_size, step_size):
        end = min(start + window_size, x.size)
        chunk = x[start:end]
        freqs, amps = _fft_amplitude(chunk, fs)
        mask = (freqs >= low) & (freqs <= high)
        if not np.any(mask):
            peak_freq = 0.0
            ratio = 0.0
        else:
            sub_freqs = freqs[mask]
            sub_amps = amps[mask]
            peak_idx = int(np.argmax(sub_amps))
            peak_freq = float(sub_freqs[peak_idx])
            ratio = float(sub_amps[peak_idx] / (np.median(sub_amps) + 1e-12))
        times.append(float((start + chunk.size / 2.0) / fs))
        freqs_out.append(peak_freq)
        prominence_ratios.append(ratio)
    freq_arr = np.asarray(freqs_out, dtype=float)
    ratios = np.asarray(prominence_ratios, dtype=float)
    reference = max(abs(float(reference_order)), 1e-9)
    rpm_curve = (freq_arr / reference * 60.0).tolist()
    valid = freq_arr > 0.0
    if np.sum(valid) < 2:
        confidence = 0.0
        smoothness = 0.0
    else:
        median_ratio = float(np.median(ratios[valid]))
        diffs = np.diff(freq_arr[valid])
        freq_scale = max(float(np.median(freq_arr[valid])), 1e-9)
        smoothness = float(1.0 / (1.0 + np.std(diffs) / freq_scale))
        confidence = min(np.log1p(max(median_ratio - 1.0, 0.0)) / 3.0, 1.0) * smoothness
    return {
        "time_sec": times,
        "ridge_frequency_hz": freqs_out,
        "rpm_curve": [float(value) for value in rpm_curve],
        "reference_order": float(reference_order),
        "search_band_hz": [float(low), float(high)],
        "ridge_prominence_ratio_median": float(np.median(ratios)) if ratios.size else 0.0,
        "ridge_smoothness": smoothness,
        "estimated_speed_confidence": float(confidence),
    }


def vold_kalman_filter_summary(
    signal: np.ndarray | Iterable[float],
    rpm_series: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    target_order: float = 1.0,
    smooth_window_sec: float = 0.2,
) -> dict[str, object]:
    """Separate one order with a Vold-Kalman-style smooth complex demodulation."""
    x = _as_1d(signal)
    fs = max(float(sample_rate_hz), 1.0)
    rpm = _match_length(rpm_series, x.size)
    if x.size == 0 or rpm.size == 0 or np.allclose(rpm, 0.0):
        return {
            "target_order": float(target_order),
            "component_energy_ratio": 0.0,
            "residual_energy_ratio": 1.0,
            "tracking_quality": "insufficient_speed_reference",
            "component_signal": [],
            "residual_signal": x.tolist(),
        }
    phase = phase_from_rpm(rpm, fs, target_order=target_order)
    baseband = x * np.exp(-1j * phase)
    smooth = min(max(int(fs * max(float(smooth_window_sec), 1.0 / fs)), 3), x.size)
    if smooth % 2 == 0:
        smooth += 1 if smooth < x.size else -1
    kernel = np.ones(max(smooth, 1), dtype=float) / max(smooth, 1)
    # Real-valued sinusoidal components split equally into positive and
    # negative rotating terms; after complex demodulation and low-pass
    # smoothing, double the retained baseband term to reconstruct amplitude.
    amplitude = 2.0 * np.convolve(baseband, kernel, mode="same")
    component = np.real(amplitude * np.exp(1j * phase))
    residual = x - component
    input_energy = float(np.mean(np.square(x))) + 1e-12
    component_energy = float(np.mean(np.square(component)))
    residual_energy = float(np.mean(np.square(residual)))
    return {
        "target_order": float(target_order),
        "smooth_window_samples": int(max(smooth, 1)),
        "component_energy_ratio": float(component_energy / input_energy),
        "residual_energy_ratio": float(residual_energy / input_energy),
        "mean_component_amplitude": float(np.mean(np.abs(amplitude))),
        "max_component_amplitude": float(np.max(np.abs(amplitude))) if amplitude.size else 0.0,
        "tracking_quality": "order_component_separated",
        "component_signal": component.tolist(),
        "residual_signal": residual.tolist(),
    }


def planetary_tsa_summary(
    signal: np.ndarray | Iterable[float],
    *,
    samples_per_cycle: int | None = None,
    planet_count: int | None = None,
    phase_offsets_samples: Sequence[int] | None = None,
) -> dict[str, object]:
    """Fold a signal into planet-synchronous phase bins when context is present."""
    x = _as_1d(signal)
    missing: list[str] = []
    if samples_per_cycle is None or int(samples_per_cycle) <= 0:
        missing.append("samples_per_cycle")
    if planet_count is None or int(planet_count) <= 0:
        missing.append("planet_count")
    if missing:
        return {
            "status": "insufficient_context",
            "missing_inputs": missing,
            "cycle_count": 0,
            "planet_count": int(planet_count) if planet_count else 0,
            "samples_per_cycle": int(samples_per_cycle) if samples_per_cycle else 0,
            "planet_phase_offsets_samples": [],
            "planet_rms": [],
            "repeatability_score": 0.0,
        }
    spc = int(samples_per_cycle)
    planets = int(planet_count)
    cycle_count = x.size // spc
    if cycle_count < 2:
        return {
            "status": "insufficient_cycles",
            "missing_inputs": [],
            "cycle_count": int(cycle_count),
            "planet_count": planets,
            "samples_per_cycle": spc,
            "planet_phase_offsets_samples": [],
            "planet_rms": [],
            "repeatability_score": 0.0,
        }
    trimmed = x[: cycle_count * spc]
    cycles = trimmed.reshape(cycle_count, spc)
    if phase_offsets_samples is None:
        offsets = [int(round(idx * spc / planets)) % spc for idx in range(planets)]
        phase_source = "even_spacing_assumption"
    else:
        offsets = [int(offset) % spc for offset in phase_offsets_samples[:planets]]
        phase_source = "provided_phase_offsets"
        if len(offsets) < planets:
            offsets.extend(int(round(idx * spc / planets)) % spc for idx in range(len(offsets), planets))
            phase_source = "provided_and_even_spacing_fallback"
    planet_averages: list[list[float]] = []
    planet_rms: list[float] = []
    repeatabilities: list[float] = []
    for offset in offsets:
        aligned = np.roll(cycles, -offset, axis=1)
        averaged = np.mean(aligned, axis=0)
        planet_averages.append(averaged.tolist())
        planet_rms.append(float(np.sqrt(np.mean(np.square(averaged)))))
        if cycle_count >= 2:
            corrs = []
            for row in aligned:
                row_std = float(np.std(row))
                avg_std = float(np.std(averaged))
                if row_std > 1e-12 and avg_std > 1e-12:
                    corrs.append(float(np.corrcoef(row, averaged)[0, 1]))
            repeatabilities.append(float(np.nanmean(corrs)) if corrs else 0.0)
    return {
        "status": "computed",
        "missing_inputs": [],
        "cycle_count": int(cycle_count),
        "planet_count": planets,
        "samples_per_cycle": spc,
        "planet_phase_offsets_samples": offsets,
        "phase_source": phase_source,
        "planet_rms": planet_rms,
        "repeatability_score": float(np.mean(repeatabilities)) if repeatabilities else 0.0,
        "planet_averages": planet_averages,
    }
