from __future__ import annotations

import numpy as np
from scipy.signal import coherence


def multi_channel_coherence_summary(
    data: np.ndarray,
    sample_rate_hz: float,
    *,
    channel_a: int = 0,
    channel_b: int = 1,
    nperseg: int = 512,
    max_freq_hz: float | None = None,
) -> dict[str, object]:
    """Compute magnitude-squared coherence between two signal channels."""
    matrix = np.asarray(data, dtype=float)
    if matrix.ndim == 1:
        matrix = matrix.reshape(-1, 1)
    if matrix.shape[1] < 2:
        raise ValueError("multi_channel_coherence requires at least two channels")
    if channel_a >= matrix.shape[1] or channel_b >= matrix.shape[1]:
        raise ValueError("channel index out of range")
    nperseg = max(8, min(int(nperseg), int(matrix.shape[0])))
    freqs, coh = coherence(
        matrix[:, channel_a],
        matrix[:, channel_b],
        fs=sample_rate_hz,
        nperseg=nperseg,
    )
    if max_freq_hz is not None:
        mask = freqs <= max_freq_hz
        freqs = freqs[mask]
        coh = coh[mask]
    peak_idx = int(np.argmax(coh)) if coh.size else 0
    high_mask = coh >= 0.8 if coh.size else np.asarray([], dtype=bool)
    return {
        "channel_a": channel_a,
        "channel_b": channel_b,
        "frequency_bins": int(freqs.size),
        "peak_coherence": float(coh[peak_idx]) if coh.size else 0.0,
        "peak_frequency_hz": float(freqs[peak_idx]) if coh.size else 0.0,
        "mean_coherence": float(np.mean(coh)) if coh.size else 0.0,
        "high_coherence_fraction": float(np.mean(high_mask)) if coh.size else 0.0,
        "freq_preview": freqs[:300].round(6).tolist(),
        "coherence_preview": coh[:300].round(8).tolist(),
    }
