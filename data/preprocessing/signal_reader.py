"""阶段 2：信号读取器（``data.preprocessing.signal_reader``）。

把 ``object_store`` 里的 ``file_uri`` 解析成 numpy 数组，给 quality skill
（saturation/missing/stationarity/...）使用。

阶段 2 简化策略：
- 一次性读完整个文件（``read``），不做 chunk；
- 支持 CSV / NPY / NPZ / MAT / HDF5 / Parquet 的常见矩阵形式；
- 一维数据自动 reshape 为 (N, 1)，统一二维语义。

阶段 3+ 长信号场景下会切换到 chunk_reader 流式扫描；这里保持最小实现。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from data.ingestion.hdf5_loader import _parse_hdf5
from data.ingestion.mat_loader import _parse_mat
from data.ingestion.npz_loader import load_npz_array
from data.ingestion.parquet_loader import load_parquet_array
from data.storage.local_store import LocalObjectStore


class SignalReader:
    """从 LocalObjectStore 读取信号文件。"""

    def __init__(self, store: LocalObjectStore):
        self.store = store

    def read(self, file_uri: str) -> np.ndarray:
        """通过 ``object_store`` 解析 URI 后委托 ``read_path``。"""
        path = self.store.resolve_uri(file_uri)
        return self.read_path(path)

    @staticmethod
    def read_path(path: Path) -> np.ndarray:
        """直接按本地路径读取，便于单元测试或离线工具复用。"""
        suffix = path.suffix.lower()
        if suffix == ".csv":
            data = pd.read_csv(path).to_numpy(dtype=float)
        elif suffix == ".npy":
            data = np.load(path)
        elif suffix == ".npz":
            data = load_npz_array(path)
        elif suffix == ".mat":
            data, _variable = _parse_mat(path)
        elif suffix in (".h5", ".hdf5"):
            data = _parse_hdf5(path)
        elif suffix in (".parquet", ".pq"):
            data = load_parquet_array(path)
        else:
            raise ValueError(f"unsupported file format: {path.suffix}")
        if data.ndim == 1:
            # 单通道也要二维化，下游 quality 函数统一假设 shape=(N, C)
            data = data.reshape(-1, 1)
        return data
