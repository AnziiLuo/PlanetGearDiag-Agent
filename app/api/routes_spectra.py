"""频谱回读路由（``/api/spectra``）——前端"频谱观测"面板的数据源。

立场（前端修改建议.md §四 P1）：
- offload npz（``object_store/_tool_outputs/{tool_call_id}.npz``）由 array_stripper
  在 skill 运行时自动落盘，本路由只读，不触发任何计算；
- 大数组不整段返回：按频段裁剪 + 均匀降采样（保峰：每格取最大幅值 bin），
  默认 ``max_points=2000`` 足够 SVG/canvas 渲染；
- 理论网格（GMF / sideband_candidates）由既有 ``/api/context/{session_id}/reference``
  提供，本路由不重复。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.dependencies import db_dep, get_object_store
from db.repositories.tool_call_repository import ToolCallRepository

router = APIRouter(prefix="/api/spectra", tags=["spectra"])

_PREFERRED_SKILLS = (
    # 供前端默认选谱: 分辨率/判别价值优先级
    "sideband_rule_checker",   # 0.1 Hz 高分辨 Welch
    "peak_to_theory_matcher",  # 高分辨 welch
    "spectral_recon",          # 全 Nyquist 粗 PSD
    "envelope_spectrum",       # 包络谱
)


def _offload_dir() -> Path:
    store = get_object_store()
    return Path(store.root) / "_tool_outputs"


def _load_xy(npz_path: Path) -> tuple[np.ndarray, np.ndarray]:
    with np.load(npz_path) as data:
        keys = list(data.keys())
        x_key = next((k for k in keys if k.endswith("x_values")), None)
        y_key = next((k for k in keys if k.endswith("y_values")), None)
        if x_key is None or y_key is None:
            raise HTTPException(status_code=422, detail=f"no x/y spectrum arrays; keys={keys[:8]}")
        return np.asarray(data[x_key], dtype=float), np.asarray(data[y_key], dtype=float)


@router.get("/session/{session_id}")
def list_session_spectra(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    """列出本 session 有可渲染谱 (x/y 数组) 的 tool_call, 按判别价值 + 新近排序。"""
    base = _offload_dir()
    items: list[dict[str, object]] = []
    for recency, tc in enumerate(reversed(ToolCallRepository(db).list_by_session(session_id))):
        npz = base / f"{tc.tool_call_id}.npz"
        if not npz.exists():
            continue
        try:
            with np.load(npz) as data:
                keys = list(data.keys())
        except Exception:  # noqa: BLE001 — 损坏文件跳过
            continue
        if not any(k.endswith("x_values") for k in keys) or not any(k.endswith("y_values") for k in keys):
            continue  # 时域数组等非谱 offload, 前端渲染不了, 不列
        items.append(
            {
                "tool_call_id": tc.tool_call_id,
                "skill": tc.skill_name,
                "size_bytes": npz.stat().st_size,
                "preferred_rank": (
                    _PREFERRED_SKILLS.index(tc.skill_name)
                    if tc.skill_name in _PREFERRED_SKILLS
                    else len(_PREFERRED_SKILLS)
                ),
                "_recency": recency,
            }
        )
    items.sort(key=lambda it: (it["preferred_rank"], it["_recency"]))
    for it in items:
        it.pop("_recency", None)
    return {"spectra": items}


@router.get("/{tool_call_id}")
def read_spectrum(
    tool_call_id: str,
    x_min_hz: float = Query(default=0.0, ge=0.0),
    x_max_hz: float | None = Query(default=None),
    max_points: int = Query(default=2000, ge=50, le=20000),
) -> dict[str, object]:
    """按频段裁剪 + 保峰降采样返回谱数据。"""
    npz_path = _offload_dir() / f"{tool_call_id}.npz"
    if not npz_path.exists():
        raise HTTPException(status_code=404, detail=f"no offloaded arrays for {tool_call_id}")
    freqs, amps = _load_xy(npz_path)
    if freqs.size < 2:
        raise HTTPException(status_code=422, detail="spectrum too short")
    x_max = float(x_max_hz) if x_max_hz is not None and x_max_hz > x_min_hz else float(freqs[-1])
    mask = (freqs >= x_min_hz) & (freqs <= x_max)
    if not bool(np.any(mask)):
        raise HTTPException(status_code=422, detail=f"empty range [{x_min_hz}, {x_max}]")
    f_sel, a_sel = freqs[mask], amps[mask]
    resolution = float(f_sel[1] - f_sel[0]) if f_sel.size > 1 else 0.0

    if f_sel.size > max_points:
        # 保峰降采样: 均分 max_points 格, 每格取最大幅值的 bin (谱峰不被抽稀抹掉)
        edges = np.linspace(0, f_sel.size, max_points + 1, dtype=int)
        keep: list[int] = []
        for lo, hi in zip(edges[:-1], edges[1:]):
            if hi > lo:
                keep.append(lo + int(np.argmax(a_sel[lo:hi])))
        idx = np.asarray(keep, dtype=int)
        f_sel, a_sel = f_sel[idx], a_sel[idx]

    return {
        "tool_call_id": tool_call_id,
        "x_min_hz": float(x_min_hz),
        "x_max_hz": float(x_max),
        "frequency_resolution_hz": resolution,
        "point_count": int(f_sel.size),
        "downsampled": bool(f_sel.size < int(np.count_nonzero(mask))),
        "frequencies": [round(float(v), 6) for v in f_sel],
        "amplitudes": [float(v) for v in a_sel],
    }
