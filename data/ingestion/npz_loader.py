from __future__ import annotations

from pathlib import Path

import numpy as np


def load_npz_array(path: Path) -> np.ndarray:
    """Load a signal matrix from an NPZ archive.

    The preferred keys are ``signal``, ``data`` and ``x``. If none is present,
    the first array in the archive is used. This keeps the loader deterministic
    while still handling common exported bundles.
    """
    with np.load(path) as archive:
        keys = list(archive.files)
        for key in ("signal", "data", "x"):
            if key in archive:
                return np.asarray(archive[key], dtype=float)
        if keys:
            return np.asarray(archive[keys[0]], dtype=float)
    raise ValueError(f"NPZ file {path.name} does not contain any arrays")


def load_npz_preview(path: Path, sampling_rate_hz: float) -> dict[str, object]:
    data = load_npz_array(path)
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    sample_count = int(data.shape[0])
    channel_count = int(data.shape[1])
    duration_sec = sample_count / sampling_rate_hz
    return {
        "sample_count": sample_count,
        "channel_count": channel_count,
        "duration_sec": float(duration_sec),
        "file_format": "npz",
        "mean": np.mean(data, axis=0).round(6).tolist(),
        "std": np.std(data, axis=0).round(6).tolist(),
    }
