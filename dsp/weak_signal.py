from __future__ import annotations

import numpy as np
from scipy.signal import medfilt, wiener


def adaptive_denoising_summary(signal: np.ndarray, *, method: str = "wiener", kernel_size: int = 9) -> dict[str, object]:
    """Apply a conservative deterministic denoising pass and summarize SNR proxy change."""
    x = np.asarray(signal, dtype=float)
    kernel_size = max(3, int(kernel_size) | 1)
    if method == "median":
        filtered = medfilt(x, kernel_size=kernel_size)
    else:
        filtered = wiener(x, mysize=kernel_size)
    residual = x - filtered
    before_noise = float(np.std(x - np.mean(x))) if x.size else 0.0
    residual_noise = float(np.std(residual)) if residual.size else 0.0
    filtered_energy = float(np.mean(filtered**2)) if filtered.size else 0.0
    residual_energy = float(np.mean(residual**2)) if residual.size else 0.0
    snr_proxy = filtered_energy / (residual_energy + 1e-12)
    return {
        "method": method,
        "kernel_size": kernel_size,
        "input_std": before_noise,
        "residual_std": residual_noise,
        "snr_proxy": float(snr_proxy),
        "energy_retention": float(filtered_energy / (float(np.mean(x**2)) + 1e-12)) if x.size else 0.0,
        "filtered_preview": filtered[:300].round(8).tolist(),
        "residual_preview": residual[:300].round(8).tolist(),
    }
