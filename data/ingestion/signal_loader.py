from __future__ import annotations

from pathlib import Path

from data.ingestion.csv_loader import load_csv_preview
from data.ingestion.hdf5_loader import load_hdf5_preview
from data.ingestion.mat_loader import load_mat_preview
from data.ingestion.npy_loader import load_npy_preview
from data.ingestion.npz_loader import load_npz_preview
from data.ingestion.parquet_loader import load_parquet_preview


def infer_file_format(path: Path) -> str:
    """根据文件后缀推断解析器名称。

    CSV/NPY/NPZ 为零额外依赖路径；MAT/HDF5/Parquet 支持常见简单结构，
    缺少解析依赖或结构不识别时抛出明确异常。
    """
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return "csv"
    if suffix == ".npy":
        return "npy"
    if suffix == ".npz":
        return "npz"
    if suffix == ".mat":
        return "mat"
    if suffix in (".h5", ".hdf5"):
        return "hdf5"
    if suffix in (".parquet", ".pq"):
        return "parquet"
    raise ValueError(f"unsupported file format: {suffix}")


def load_signal_preview(path: Path, sampling_rate_hz: float) -> dict[str, object]:
    """统一入口：根据格式分发到具体 loader，返回 ``SignalPreview`` 兼容 dict。"""
    file_format = infer_file_format(path)
    if file_format == "csv":
        return load_csv_preview(path, sampling_rate_hz)
    if file_format == "npy":
        return load_npy_preview(path, sampling_rate_hz)
    if file_format == "npz":
        return load_npz_preview(path, sampling_rate_hz)
    if file_format == "mat":
        return load_mat_preview(path, sampling_rate_hz)
    if file_format == "hdf5":
        return load_hdf5_preview(path, sampling_rate_hz)
    if file_format == "parquet":
        return load_parquet_preview(path, sampling_rate_hz)
    raise ValueError(f"unsupported file format: {file_format}")
