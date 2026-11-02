"""MAT 文件 (Matlab v5/v7) 占位 loader。

阶段 1 不强制实现真正的 MAT 解析（依赖 ``scipy.io.loadmat`` 或 ``h5py``，
且工业现场 MAT 文件结构差异很大）。这里提供一个**契约层**：

* 接口与 ``load_csv_preview`` / ``load_npy_preview`` 完全一致；
* 调用时若 scipy 缺失或文件结构无法识别，抛出明确的 ``NotImplementedError``，
  避免上层链路把异常误当成 IO 错误。

阶段 3 / 阶段 4 实际接入 MAT 数据后，把 ``_parse_mat`` 改成真实实现即可。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np


def load_mat_preview(path: Path, sampling_rate_hz: float) -> dict[str, object]:
    """读取 MAT 文件 head 数据并返回 SignalPreview 兼容 dict。

    阶段 1 仅支持最简单的形式：MAT 中包含一个 N×C 的二维实数数组（变量名匹配
    `signal` / `data` / `x`）。其他结构请等到阶段 3 真正接入再扩展。
    A1 (PoC改进建议): preview 带回选中的变量名 (``mat_variable``), 供 ingest 写进
    signals.metadata_json 备审计。
    """
    data, variable_name = _parse_mat(path)
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    sample_count = int(data.shape[0])
    channel_count = int(data.shape[1])
    duration_sec = sample_count / sampling_rate_hz
    return {
        "sample_count": sample_count,
        "channel_count": channel_count,
        "duration_sec": float(duration_sec),
        "file_format": "mat",
        "mat_variable": variable_name,
        "mean": np.mean(data, axis=0).round(6).tolist(),
        "std": np.std(data, axis=0).round(6).tolist(),
    }


_PREFERRED_MAT_NAMES = ("signal", "data", "x")


def _parse_mat(path: Path) -> tuple[np.ndarray, str]:
    """用 scipy 解析 MAT, 返回 (数组, 变量名)。

    A1 (PoC改进建议): 多个候选信号数组且无一命中常见命名时**报错列出变量名**,
    让调用方显式指定 —— 此前静默回退取第一个 ndarray, 多变量 .mat (振动+转速
    通道并存) 会选错且无告警, 分析错通道是灾难性静默错误。
    候选 = 元素数 ≥2 的数值 ndarray (1×1 标量如 fs 不算)。
    """
    try:
        from scipy.io import loadmat  # type: ignore[import-not-found]
    except Exception as exc:  # pragma: no cover
        raise NotImplementedError(
            "MAT loader requires scipy. Install scipy or convert to CSV/NPY."
        ) from exc

    raw: dict[str, Any] = loadmat(path)
    # 跳过 scipy 注入的元数据字段
    candidates = {k: v for k, v in raw.items() if not k.startswith("__")}
    # 优先匹配常见命名
    for name in _PREFERRED_MAT_NAMES:
        if name in candidates and isinstance(candidates[name], np.ndarray):
            return np.asarray(candidates[name], dtype=float), name
    signal_like = {
        k: v
        for k, v in candidates.items()
        if isinstance(v, np.ndarray) and v.size >= 2 and np.issubdtype(np.asarray(v).dtype, np.number)
    }
    if len(signal_like) == 1:
        name, value = next(iter(signal_like.items()))
        return np.asarray(value, dtype=float), name
    if len(signal_like) > 1:
        listing = ", ".join(f"{k}{tuple(v.shape)}" for k, v in signal_like.items())
        raise ValueError(
            f"MAT file {path.name} contains multiple candidate signal arrays: {listing}. "
            f"Rename the target variable to one of {_PREFERRED_MAT_NAMES} or split the file — "
            "silently picking the first array risks analysing the wrong channel."
        )
    raise NotImplementedError(
        f"Could not locate signal array in MAT file {path.name}."
        " Stage 1 only supports MAT files with a top-level numeric array."
    )
