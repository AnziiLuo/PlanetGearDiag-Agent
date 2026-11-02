from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def load_csv_preview(path: Path, sampling_rate_hz: float) -> dict[str, object]:
    df = pd.read_csv(path)
    data = df.to_numpy(dtype=float)
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    sample_count = int(data.shape[0])
    channel_count = int(data.shape[1])
    duration_sec = sample_count / sampling_rate_hz
    return {
        "sample_count": sample_count,
        "channel_count": channel_count,
        "duration_sec": float(duration_sec),
        "file_format": "csv",
        "mean": np.mean(data, axis=0).round(6).tolist(),
        "std": np.std(data, axis=0).round(6).tolist(),
    }
