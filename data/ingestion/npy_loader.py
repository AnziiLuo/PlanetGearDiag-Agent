from __future__ import annotations

from pathlib import Path

import numpy as np


def load_npy_preview(path: Path, sampling_rate_hz: float) -> dict[str, object]:
    data = np.load(path)
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    sample_count = int(data.shape[0])
    channel_count = int(data.shape[1])
    duration_sec = sample_count / sampling_rate_hz
    return {
        "sample_count": sample_count,
        "channel_count": channel_count,
        "duration_sec": float(duration_sec),
        "file_format": "npy",
        "mean": np.mean(data, axis=0).round(6).tolist(),
        "std": np.std(data, axis=0).round(6).tolist(),
    }
