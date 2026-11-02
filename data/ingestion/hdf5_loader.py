"""HDF5 占位 loader。

阶段 1 仅做最小可用实现：要求 HDF5 文件里有一个 dataset，名字为 ``signal`` /
``data`` / ``x`` 之一，是 ``N×C`` 的实数数组。

未来阶段：要支持 NI-DAQ / DEWESoft / 自研采集软件导出的更复杂分组结构，
请把 ``_parse_hdf5`` 替换为根据 schema 选择 dataset 的版本。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np


def load_hdf5_preview(path: Path, sampling_rate_hz: float) -> dict[str, object]:
    """读取 HDF5 顶层信号 dataset 并返回 preview dict。"""
    data = _parse_hdf5(path)
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    sample_count = int(data.shape[0])
    channel_count = int(data.shape[1])
    duration_sec = sample_count / sampling_rate_hz
    return {
        "sample_count": sample_count,
        "channel_count": channel_count,
        "duration_sec": float(duration_sec),
        "file_format": "hdf5",
        "mean": np.mean(data, axis=0).round(6).tolist(),
        "std": np.std(data, axis=0).round(6).tolist(),
    }


def _parse_hdf5(path: Path) -> np.ndarray:
    try:
        import h5py  # type: ignore[import-not-found]
    except Exception as exc:  # pragma: no cover
        raise NotImplementedError(
            "HDF5 loader requires h5py. Install h5py or convert to CSV/NPY."
        ) from exc

    with h5py.File(path, "r") as fh:
        # 优先尝试常见命名
        for name in ("signal", "data", "x"):
            if name in fh:
                return np.asarray(fh[name][...], dtype=float)
        # 回退：取第一个 dataset
        for key in fh.keys():
            obj = fh[key]
            if hasattr(obj, "shape") and getattr(obj, "shape", None):
                return np.asarray(obj[...], dtype=float)
    raise NotImplementedError(
        f"Could not locate signal dataset in HDF5 file {path.name}."
    )
