from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def load_parquet_array(path: Path) -> np.ndarray:
    """Load numeric signal columns from a Parquet file."""
    try:
        frame = pd.read_parquet(path)
    except ImportError as exc:  # pragma: no cover - depends on optional parquet engine
        raise NotImplementedError(
            "Parquet loader requires pyarrow or fastparquet. Install one of them or convert to CSV/NPY."
        ) from exc
    numeric = frame.select_dtypes(include=["number"])
    if numeric.empty:
        raise ValueError(f"Parquet file {path.name} does not contain numeric signal columns")
    return numeric.to_numpy(dtype=float)


def load_parquet_preview(path: Path, sampling_rate_hz: float) -> dict[str, object]:
    data = load_parquet_array(path)
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    sample_count = int(data.shape[0])
    channel_count = int(data.shape[1])
    duration_sec = sample_count / sampling_rate_hz
    return {
        "sample_count": sample_count,
        "channel_count": channel_count,
        "duration_sec": float(duration_sec),
        "file_format": "parquet",
        "mean": np.mean(data, axis=0).round(6).tolist(),
        "std": np.std(data, axis=0).round(6).tolist(),
    }
