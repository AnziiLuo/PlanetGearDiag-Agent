"""峰值检测（``dsp.peaks``）。

包装 ``scipy.signal.find_peaks``，统一输出为 ``PeakItem`` 列表。

立场：
- 显著性（prominence）比绝对幅值更可靠，``min_prominence`` 是主参数；
- 检测出的峰按 ``amplitude`` 降序排列，便于上游取 top-K；
- ``source_skill`` 字段强制要求，方便 trace 与多 skill 峰合并去重。

默认 ``min_prominence`` 从
``configs/dsp_thresholds.yaml.peak_detection.default.min_prominence`` 读取
（缺省 0.0，与历史一致）；caller 显式传值仍然优先。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.signal import find_peaks

from core.config import get_peak_detection_default
from schemas.peak_schema import PeakItem


@dataclass
class PeakDetectionInfo:
    domain: str
    min_prominence: float
    min_prominence_pct: float | None
    min_distance_bins: int | None
    min_distance_hz: float | None
    mask_below_x: float | None
    max_peak_count: int | None
    raw_peak_count: int
    filtered_peak_count: int
    returned_peak_count: int
    y_max: float
    source: dict[str, str]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class PeakDetectionResult:
    filtered_peaks: list[PeakItem]
    display_peaks: list[PeakItem]
    info: PeakDetectionInfo


def detect_peaks(
    x_values: list[float],
    y_values: list[float],
    source_skill: str,
    min_prominence: float | None = None,
) -> list[PeakItem]:
    """从一对 (x, y) 数组中检测峰，返回按 amplitude 降序的 PeakItem 列表。

    - ``min_prominence``：scipy.find_peaks 的 prominence 阈值；
      ``None`` → 从 ``configs/dsp_thresholds.yaml.peak_detection.default.min_prominence``
      读取（缺省 0.0，返回所有局部极大值，包括噪声）；
    - 若 ``y_values`` 为空，直接返回空列表。
    """
    if min_prominence is None:
        cfg = get_peak_detection_default()
        try:
            min_prominence = float(cfg.get("min_prominence", 0.0))
        except (TypeError, ValueError):
            min_prominence = 0.0
    x = np.asarray(x_values, dtype=float)
    y = np.asarray(y_values, dtype=float)
    if y.size == 0:
        return []
    peak_indices, properties = find_peaks(y, prominence=min_prominence)
    prominences = properties.get("prominences", np.zeros_like(peak_indices, dtype=float))
    peaks: list[PeakItem] = []
    for idx, prominence in zip(peak_indices, prominences):
        peaks.append(
            PeakItem(
                x_value=float(x[idx]),
                amplitude=float(y[idx]),
                prominence=float(prominence),
                source_skill=source_skill,
            )
        )
    # 按幅值降序，便于上游 top-K
    peaks.sort(key=lambda item: item.amplitude, reverse=True)
    return peaks


def detect_peaks_configured(
    x_values: list[float],
    y_values: list[float],
    source_skill: str,
    *,
    domain: str,
    overrides: dict[str, object] | None = None,
) -> PeakDetectionResult:
    """Detect peaks using ``configs/dsp_thresholds.yaml.peak_detection.<domain>``.

    ``detect_peaks`` intentionally keeps its historical list-only return value.
    This configured wrapper adds threshold provenance and a separate display
    list so algorithmic scans are not affected by top-N truncation.
    """
    overrides = overrides or {}
    cfg = get_peak_detection_default(domain)
    x = np.asarray(x_values, dtype=float)
    y = np.asarray(y_values, dtype=float)
    y_max = float(np.max(y)) if y.size else 0.0
    source: dict[str, str] = {}

    explicit_prom = overrides.get("min_prominence")
    min_prominence_pct: float | None = None
    if explicit_prom is not None:
        try:
            min_prominence = float(explicit_prom)
            source["min_prominence"] = "user"
        except (TypeError, ValueError):
            min_prominence = 0.0
            source["min_prominence"] = "fallback"
    else:
        raw_pct = overrides.get("min_prominence_pct", cfg.get("min_prominence_pct"))
        try:
            min_prominence_pct = float(raw_pct)
        except (TypeError, ValueError):
            min_prominence_pct = None
        if min_prominence_pct is not None:
            min_prominence = max(0.0, y_max * min_prominence_pct / 100.0)
            source["min_prominence"] = f"config:{domain}.min_prominence_pct"
        else:
            try:
                min_prominence = float(cfg.get("min_prominence", 0.0))
            except (TypeError, ValueError):
                min_prominence = 0.0
            source["min_prominence"] = f"config:{domain}.min_prominence"

    min_distance_hz = _optional_float(overrides.get("min_distance_hz", cfg.get("min_distance_hz")))
    min_distance_bins = _optional_int(overrides.get("min_distance_bins", cfg.get("min_distance_bins")))
    if min_distance_bins is None and min_distance_hz is not None:
        min_distance_bins = _hz_to_bins(x, min_distance_hz)

    mask_below_x = _optional_float(
        overrides.get(
            "mask_below_x",
            overrides.get("mask_dc_below_hz", cfg.get("mask_dc_below_hz")),
        )
    )
    max_peak_count = _optional_int(overrides.get("max_peak_count", cfg.get("max_peak_count")))

    if y.size == 0:
        info = PeakDetectionInfo(
            domain=domain,
            min_prominence=min_prominence,
            min_prominence_pct=min_prominence_pct,
            min_distance_bins=min_distance_bins,
            min_distance_hz=min_distance_hz,
            mask_below_x=mask_below_x,
            max_peak_count=max_peak_count,
            raw_peak_count=0,
            filtered_peak_count=0,
            returned_peak_count=0,
            y_max=y_max,
            source=source,
        )
        return PeakDetectionResult([], [], info)

    kwargs: dict[str, object] = {"prominence": min_prominence}
    if min_distance_bins is not None and min_distance_bins > 0:
        kwargs["distance"] = min_distance_bins
    peak_indices, properties = find_peaks(y, **kwargs)
    raw_peak_count = int(len(peak_indices))
    prominences = properties.get("prominences", np.zeros_like(peak_indices, dtype=float))

    filtered_peaks: list[PeakItem] = []
    for idx, prominence in zip(peak_indices, prominences):
        x_value = float(x[idx])
        if mask_below_x is not None and x_value < mask_below_x:
            continue
        filtered_peaks.append(
            PeakItem(
                x_value=x_value,
                amplitude=float(y[idx]),
                prominence=float(prominence),
                source_skill=source_skill,
            )
        )
    filtered_peaks.sort(key=lambda item: item.amplitude, reverse=True)
    display_peaks = filtered_peaks[:max_peak_count] if max_peak_count and max_peak_count > 0 else list(filtered_peaks)
    info = PeakDetectionInfo(
        domain=domain,
        min_prominence=min_prominence,
        min_prominence_pct=min_prominence_pct,
        min_distance_bins=min_distance_bins,
        min_distance_hz=min_distance_hz,
        mask_below_x=mask_below_x,
        max_peak_count=max_peak_count,
        raw_peak_count=raw_peak_count,
        filtered_peak_count=len(filtered_peaks),
        returned_peak_count=len(display_peaks),
        y_max=y_max,
        source=source,
    )
    return PeakDetectionResult(filtered_peaks, display_peaks, info)


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _hz_to_bins(x: np.ndarray, distance_hz: float) -> int | None:
    if distance_hz <= 0 or x.size < 2:
        return None
    diffs = np.diff(np.sort(np.unique(x)))
    positive = diffs[diffs > 0]
    if positive.size == 0:
        return None
    step = float(np.median(positive))
    if step <= 0:
        return None
    return max(1, int(round(distance_hz / step)))
