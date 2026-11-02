"""图谱 artifact 生成（``dsp.artifacts``）。

立场：每个 skill 都必须输出可复核的 PNG 图。``save_line_plot``
集中处理 matplotlib 调用 + 路径生成 + ArtifactRecord 构造。

注意事项：
- 强制使用 ``Agg`` 后端，避免 headless 服务器报错；
- 图保存路径 = ``artifact_root / session_id / analysis_result_id / <type>.png``；
- ``uri = local://<rel_path>``，由 ``app/api/routes_artifacts`` 解析为 FileResponse。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # headless 模式，避免 Streamlit / FastAPI 进程内 Tk 报错
import matplotlib.pyplot as plt
import numpy as np

from core.ids import new_artifact_id
from schemas.artifact_schema import ArtifactRecord

# 抽稀阈值: 超过该点数的折线图按均匀步长抽稀 (纯显示用途; 2.4M 点的全时程包络
# 既慢又把 PNG 撑到数 MB, 视觉上毫无增益)。
_MAX_PLOT_POINTS = 120_000


def significant_x_max(
    x_values: list[float],
    y_values: list[float],
    *,
    energy_fraction: float = 0.995,
    pad: float = 1.3,
    trim_threshold: float = 0.6,
) -> float | None:
    """谱类曲线的"有效内容右边界": 累积能量 (|y|²) 达 ``energy_fraction`` 的 x 位置 × pad。

    诊断谱的调制内容通常集中在低频段, 而数组一路铺到 Nyquist —— 全画会把有效
    内容压缩到原点附近 (2026-07-12 报告反馈)。返回 None 表示不值得截
    (边界已 ≥ ``trim_threshold`` × 全range, 截了也省不了多少)。
    """
    try:
        x = np.asarray(x_values, dtype=float)
        y = np.asarray(y_values, dtype=float)
        if x.size < 16 or y.size != x.size:
            return None
        energy = y * y
        total = float(energy.sum())
        if total <= 0:
            return None
        cutoff_idx = int(np.searchsorted(np.cumsum(energy), energy_fraction * total))
        cutoff_idx = min(cutoff_idx, x.size - 1)
        x_max = float(x[cutoff_idx]) * pad
        x_lo, x_hi = float(x[0]), float(x[-1])
        if x_hi <= x_lo:
            return None
        if (x_max - x_lo) >= trim_threshold * (x_hi - x_lo):
            return None
        return min(x_max, x_hi)
    except Exception:  # noqa: BLE001 — 显示辅助, 任何异常都退回全量
        return None


def save_line_plot(
    artifact_root: Path,
    session_id: str,
    analysis_result_id: str,
    artifact_type: str,
    x_values: list[float],
    y_values: list[float],
    x_label: str,
    y_label: str,
    title: str,
    x_max: float | None = None,
    x_min: float | None = None,
) -> ArtifactRecord:
    """绘制单条折线图并保存为 PNG。

    返回 ArtifactRecord（``uri`` 形式 ``local://<rel>``）；调用方再写入数据库。
    ``x_max``/``x_min``: 只影响绘图范围 (数据/evidence 不动)。调用方用 ``significant_x_max``
    或领域知识 (如 l_max×GMF; 倒谱的参照间距倒频窗) 给出; None = 画全量。
    ``x_min`` 典型用例: 倒谱低倒频区被谱包络大幅值支配, 不裁左边界时有效峰被压成
    近零平线。
    超过 ``_MAX_PLOT_POINTS`` 的曲线均匀抽稀 (纯显示)。
    """
    rel_path = Path(session_id) / analysis_result_id / f"{artifact_type}.png"
    full_path = artifact_root / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)

    xs, ys = x_values, y_values
    if x_max is not None and len(xs) > 1 and xs[-1] > x_max:
        cut = int(np.searchsorted(np.asarray(xs, dtype=float), x_max, side="right"))
        if cut >= 8:  # 至少留一点内容, 防御异常 x_max
            xs, ys = xs[:cut], ys[:cut]
    if x_min is not None and len(xs) > 1 and float(xs[0]) < x_min:
        start = int(np.searchsorted(np.asarray(xs, dtype=float), x_min, side="left"))
        if len(xs) - start >= 8:  # 同上, 防御异常 x_min
            xs, ys = xs[start:], ys[start:]
    if len(xs) > _MAX_PLOT_POINTS:
        step = max(1, len(xs) // _MAX_PLOT_POINTS)
        xs, ys = xs[::step], ys[::step]

    plt.figure(figsize=(10, 4))
    plt.plot(xs, ys)
    plt.xlabel(x_label)
    plt.ylabel(y_label)
    plt.title(title)
    plt.tight_layout()
    plt.savefig(full_path)
    plt.close()
    return ArtifactRecord(
        artifact_id=new_artifact_id(),
        session_id=session_id,
        analysis_result_id=analysis_result_id,
        artifact_type=artifact_type,
        uri=f"local://{rel_path.as_posix()}",
        metadata={"title": title},
    )
