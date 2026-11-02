from __future__ import annotations

import numpy as np
from scipy.signal import spectrogram


def stft_energy_summary(
    signal: np.ndarray,
    sample_rate_hz: float,
    *,
    nperseg: int = 256,
    overlap: float = 0.5,
    max_freq_hz: float | None = None,
) -> dict[str, object]:
    """Compute a compact STFT/spectrogram summary for non-stationarity checks."""
    nperseg = max(8, min(int(nperseg), int(signal.size)))
    noverlap = max(0, min(int(nperseg * overlap), nperseg - 1))
    freqs, times, spec = spectrogram(
        signal,
        fs=sample_rate_hz,
        nperseg=nperseg,
        noverlap=noverlap,
        scaling="spectrum",
        mode="magnitude",
    )
    if max_freq_hz is not None:
        mask = freqs <= max_freq_hz
        freqs = freqs[mask]
        spec = spec[mask, :]
    band_energy = np.sum(spec, axis=0)
    if band_energy.size:
        mean = float(np.mean(band_energy))
        variation = float(np.std(band_energy) / (mean + 1e-12))
    else:
        variation = 0.0
    dominant_by_time = freqs[np.argmax(spec, axis=0)] if spec.size else np.asarray([], dtype=float)
    drift_hz = float(np.max(dominant_by_time) - np.min(dominant_by_time)) if dominant_by_time.size else 0.0
    return {
        "time_bins": int(times.size),
        "frequency_bins": int(freqs.size),
        "energy_variation": variation,
        "dominant_frequency_drift_hz": drift_hz,
        "max_energy": float(np.max(spec)) if spec.size else 0.0,
        "freq_preview": freqs[:200].round(6).tolist(),
        "time_preview": times[:200].round(6).tolist(),
        "energy_preview": band_energy[:200].round(12).tolist(),
    }


def spectrogram_matrix(
    signal: np.ndarray,
    sample_rate_hz: float,
    *,
    nperseg: int = 256,
    overlap: float = 0.5,
    min_freq_hz: float = 0.0,
    max_freq_hz: float | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return a magnitude spectrogram with optional frequency bounds."""
    data = np.asarray(signal, dtype=float)
    if data.size == 0:
        return np.asarray([], dtype=float), np.asarray([], dtype=float), np.asarray([[]], dtype=float)
    nperseg = max(8, min(int(nperseg), int(data.size)))
    noverlap = max(0, min(int(nperseg * overlap), nperseg - 1))
    freqs, times, spec = spectrogram(
        data,
        fs=sample_rate_hz,
        nperseg=nperseg,
        noverlap=noverlap,
        scaling="spectrum",
        mode="magnitude",
    )
    high = float(max_freq_hz) if max_freq_hz is not None else float(sample_rate_hz) / 2.0
    mask = (freqs >= float(min_freq_hz)) & (freqs <= high)
    return freqs[mask], times, spec[mask, :]


def cwt_analysis_summary(
    signal: np.ndarray,
    sample_rate_hz: float,
    *,
    min_freq_hz: float = 1.0,
    max_freq_hz: float | None = None,
    frequency_bins: int = 48,
    wavelet_cycles: float = 6.0,
) -> dict[str, object]:
    """Compute a compact Morlet-CWT energy summary."""
    data = np.asarray(signal, dtype=float)
    if data.size == 0:
        return {
            "frequency_bins": 0,
            "time_bins": 0,
            "dominant_frequency_hz": 0.0,
            "ridge_drift_hz": 0.0,
            "max_energy": 0.0,
        }
    fs = max(float(sample_rate_hz), 1.0)
    high = min(float(max_freq_hz) if max_freq_hz is not None else fs / 3.0, fs / 2.0)
    low = max(float(min_freq_hz), fs / max(data.size, 1))
    bins = max(int(frequency_bins), 4)
    freqs = np.linspace(low, high, bins)
    centered = data - float(np.mean(data))
    energies: list[np.ndarray] = []
    for freq in freqs:
        sigma_t = max(float(wavelet_cycles) / (2.0 * np.pi * max(freq, 1e-9)), 1.0 / fs)
        half_width = min(int(round(4.0 * sigma_t * fs)), max(data.size // 2, 1))
        tau = np.arange(-half_width, half_width + 1, dtype=float) / fs
        wavelet = np.exp(2j * np.pi * freq * tau) * np.exp(-(tau**2) / (2.0 * sigma_t**2))
        wavelet = wavelet - np.mean(wavelet)
        norm = np.sqrt(np.sum(np.abs(wavelet) ** 2)) + 1e-12
        coeff = np.convolve(centered, np.conj(wavelet[::-1]) / norm, mode="same")
        energies.append(np.abs(coeff))
    scalogram = np.vstack(energies)
    band_energy = np.mean(scalogram, axis=1)
    ridge = freqs[np.argmax(scalogram, axis=0)] if scalogram.size else np.asarray([], dtype=float)
    dominant_idx = int(np.argmax(band_energy)) if band_energy.size else 0
    return {
        "frequency_bins": int(freqs.size),
        "time_bins": int(data.size),
        "dominant_frequency_hz": float(freqs[dominant_idx]) if freqs.size else 0.0,
        "ridge_drift_hz": float(np.max(ridge) - np.min(ridge)) if ridge.size else 0.0,
        "max_energy": float(np.max(scalogram)) if scalogram.size else 0.0,
        "frequency_preview": freqs[:200].round(6).tolist(),
        "band_energy_preview": band_energy[:200].round(12).tolist(),
        "ridge_frequency_preview": ridge[:200].round(6).tolist(),
    }


def wavelet_packet_energy_summary(
    signal: np.ndarray,
    sample_rate_hz: float,
    *,
    level: int = 3,
    max_freq_hz: float | None = None,
) -> dict[str, object]:
    """Approximate wavelet-packet band energies with dyadic FFT bands."""
    data = np.asarray(signal, dtype=float)
    if data.size == 0:
        return {"level": int(level), "band_count": 0, "bands": [], "dominant_band": None}
    fs = max(float(sample_rate_hz), 1.0)
    nyquist = fs / 2.0
    high = min(float(max_freq_hz) if max_freq_hz is not None else nyquist, nyquist)
    band_count = 2 ** max(min(int(level), 8), 1)
    spectrum = np.fft.rfft(data - float(np.mean(data)))
    freqs = np.fft.rfftfreq(data.size, d=1.0 / fs)
    power = np.abs(spectrum) ** 2
    edges = np.linspace(0.0, high, band_count + 1)
    bands: list[dict[str, float]] = []
    total = 0.0
    for idx in range(band_count):
        low = float(edges[idx])
        upper = float(edges[idx + 1])
        if idx == band_count - 1:
            mask = (freqs >= low) & (freqs <= upper)
        else:
            mask = (freqs >= low) & (freqs < upper)
        energy = float(np.sum(power[mask]))
        total += energy
        bands.append({"band_index": idx, "low_hz": low, "high_hz": upper, "energy": energy})
    for band in bands:
        band["energy_ratio"] = float(band["energy"] / (total + 1e-12))
    dominant = max(bands, key=lambda item: item["energy"]) if bands else None
    return {
        "level": int(level),
        "band_count": band_count,
        "total_energy": float(total),
        "bands": bands,
        "dominant_band": dominant,
    }


def ridge_extraction_summary(
    signal: np.ndarray,
    sample_rate_hz: float,
    *,
    nperseg: int = 256,
    overlap: float = 0.75,
    min_freq_hz: float = 0.0,
    max_freq_hz: float | None = None,
) -> dict[str, object]:
    """Extract the dominant STFT frequency ridge over time."""
    freqs, times, spec = spectrogram_matrix(
        signal,
        sample_rate_hz,
        nperseg=nperseg,
        overlap=overlap,
        min_freq_hz=min_freq_hz,
        max_freq_hz=max_freq_hz,
    )
    if freqs.size == 0 or times.size == 0 or spec.size == 0:
        return {"time_bins": 0, "ridge_frequency_hz": [], "ridge_drift_hz": 0.0, "ridge_confidence": 0.0}
    peak_indices = np.argmax(spec, axis=0)
    ridge = freqs[peak_indices]
    peak_values = spec[peak_indices, np.arange(spec.shape[1])]
    median_floor = np.median(spec, axis=0) + 1e-12
    ratios = peak_values / median_floor
    confidence = float(min(np.log1p(max(float(np.median(ratios)) - 1.0, 0.0)) / 3.0, 1.0))
    return {
        "time_bins": int(times.size),
        "frequency_bins": int(freqs.size),
        "time_sec": times.round(6).tolist(),
        "ridge_frequency_hz": ridge.round(6).tolist(),
        "ridge_drift_hz": float(np.max(ridge) - np.min(ridge)),
        "ridge_confidence": confidence,
        "ridge_prominence_ratio_median": float(np.median(ratios)),
    }


def time_frequency_peak_tracking_summary(
    signal: np.ndarray,
    sample_rate_hz: float,
    *,
    target_frequencies_hz: list[float] | None = None,
    bandwidth_hz: float = 5.0,
    nperseg: int = 256,
    overlap: float = 0.5,
    max_freq_hz: float | None = None,
) -> dict[str, object]:
    """Track STFT magnitudes around specified frequencies over time."""
    freqs, times, spec = spectrogram_matrix(
        signal,
        sample_rate_hz,
        nperseg=nperseg,
        overlap=overlap,
        min_freq_hz=0.0,
        max_freq_hz=max_freq_hz,
    )
    if freqs.size == 0 or times.size == 0 or spec.size == 0:
        return {"time_bins": 0, "tracks": {}, "track_statistics": {}}
    if not target_frequencies_hz:
        mean_energy = np.mean(spec, axis=1)
        order = np.argsort(mean_energy)[::-1][:3]
        target_frequencies_hz = [float(freqs[idx]) for idx in order]
    tracks: dict[str, list[float]] = {}
    stats: dict[str, dict[str, float]] = {}
    half_band = max(float(bandwidth_hz), 0.0) / 2.0
    for target in target_frequencies_hz:
        target_float = float(target)
        if half_band > 0.0:
            mask = (freqs >= target_float - half_band) & (freqs <= target_float + half_band)
        else:
            mask = np.zeros(freqs.size, dtype=bool)
            mask[int(np.argmin(np.abs(freqs - target_float)))] = True
        if not np.any(mask):
            values = np.zeros(times.size, dtype=float)
        else:
            values = np.max(spec[mask, :], axis=0)
        key = f"{target_float:g}"
        tracks[key] = values.round(12).tolist()
        mean = float(np.mean(values))
        stats[key] = {
            "mean_amplitude": mean,
            "max_amplitude": float(np.max(values)) if values.size else 0.0,
            "variation": float(np.std(values) / (mean + 1e-12)) if values.size else 0.0,
        }
    return {
        "time_bins": int(times.size),
        "time_sec": times.round(6).tolist(),
        "target_frequencies_hz": [float(x) for x in target_frequencies_hz],
        "bandwidth_hz": float(bandwidth_hz),
        "tracks": tracks,
        "track_statistics": stats,
    }
