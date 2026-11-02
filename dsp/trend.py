"""Windowed trend and anomaly helpers for time-domain diagnosis.

The functions in this module intentionally produce conservative summaries:
they detect deviations, anomalies, and changes in signal features, but never
turn those observations into a fault-location or severity claim.
"""
from __future__ import annotations

from typing import Iterable

import numpy as np

from dsp.statistics import statistical_features


DEFAULT_FEATURES = ("rms", "std", "peak", "crest_factor", "kurtosis")


def _as_1d(data: np.ndarray | Iterable[float]) -> np.ndarray:
    arr = np.asarray(data, dtype=float)
    if arr.ndim == 0:
        return arr.reshape(1)
    if arr.ndim == 1:
        return np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    return np.nan_to_num(arr.reshape(arr.shape[0], -1).mean(axis=1), nan=0.0, posinf=0.0, neginf=0.0)


def robust_scale(values: np.ndarray) -> float:
    """Return MAD-derived robust scale with a standard-deviation fallback."""
    finite = np.asarray(values, dtype=float)
    finite = finite[np.isfinite(finite)]
    if finite.size == 0:
        return 0.0
    median = float(np.median(finite))
    mad = float(np.median(np.abs(finite - median)))
    scale = 1.4826 * mad
    if scale <= 1e-12:
        scale = float(np.std(finite))
    return max(scale, 0.0)


def window_feature_series(
    data: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    window_sec: float = 1.0,
    stride_sec: float | None = None,
    max_windows: int = 256,
) -> dict[str, object]:
    """Compute common time-domain features on sliding windows."""
    x = _as_1d(data)
    if x.size == 0:
        return {"window_size": 0, "stride_size": 0, "time_sec": [], "features": []}
    sample_rate = max(float(sample_rate_hz), 1.0)
    window_size = max(int(sample_rate * max(float(window_sec), 1.0 / sample_rate)), 8)
    window_size = min(window_size, x.size)
    if stride_sec is None:
        stride_size = window_size
    else:
        stride_size = max(int(sample_rate * max(float(stride_sec), 1.0 / sample_rate)), 1)
    starts = list(range(0, max(x.size - window_size + 1, 1), stride_size))
    if not starts:
        starts = [0]
    if len(starts) > max_windows:
        keep = np.linspace(0, len(starts) - 1, max_windows).round().astype(int)
        starts = [starts[int(idx)] for idx in keep]
    rows: list[dict[str, float]] = []
    times: list[float] = []
    for start in starts:
        chunk = x[start : start + window_size]
        if chunk.size == 0:
            continue
        rows.append(statistical_features(chunk))
        times.append(float((start + chunk.size / 2.0) / sample_rate))
    return {
        "window_size": int(window_size),
        "stride_size": int(stride_size),
        "time_sec": times,
        "features": rows,
    }


def _feature_column(rows: list[dict[str, float]], feature: str) -> np.ndarray:
    return np.asarray([float(row.get(feature, 0.0)) for row in rows], dtype=float)


def baseline_compare_summary(
    data: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    baseline_features: dict[str, float] | None = None,
    baseline_fraction: float = 0.3,
    relative_tolerance: float = 0.2,
) -> dict[str, object]:
    """Compare current features against a provided baseline or first segment."""
    x = _as_1d(data)
    if x.size == 0:
        return {
            "baseline_source": "empty_signal",
            "baseline_deviation_score": 0.0,
            "changed_features": [],
            "abnormality_confidence": 0.0,
            "feature_deviations": {},
        }
    if baseline_features:
        source = "provided_baseline_features"
        baseline = {key: float(value) for key, value in baseline_features.items() if isinstance(value, (int, float))}
        current = statistical_features(x)
        confidence_cap = 0.95
    else:
        source = "within_signal_first_fraction"
        fraction = min(max(float(baseline_fraction), 0.05), 0.45)
        size = max(int(x.size * fraction), 8)
        size = min(size, x.size)
        baseline = statistical_features(x[:size])
        current = statistical_features(x[-size:])
        confidence_cap = 0.65
    feature_deviations: dict[str, dict[str, float]] = {}
    changed: list[str] = []
    scores: list[float] = []
    for feature in DEFAULT_FEATURES:
        if feature not in baseline or feature not in current:
            continue
        base = float(baseline[feature])
        cur = float(current[feature])
        denominator = max(abs(base) * max(float(relative_tolerance), 1e-6), 1e-9)
        normalized = abs(cur - base) / denominator
        relative_delta = (cur - base) / max(abs(base), 1e-9)
        feature_deviations[feature] = {
            "baseline": base,
            "current": cur,
            "relative_delta": float(relative_delta),
            "normalized_deviation": float(normalized),
        }
        scores.append(float(normalized))
        if normalized >= 1.0:
            changed.append(feature)
    score = float(np.mean(sorted(scores, reverse=True)[:3])) if scores else 0.0
    confidence = min(confidence_cap, score / (score + 3.0)) if score > 0 else 0.0
    return {
        "baseline_source": source,
        "baseline_deviation_score": score,
        "changed_features": changed,
        "abnormality_confidence": float(confidence),
        "feature_deviations": feature_deviations,
    }


def robust_anomaly_summary(
    data: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    window_sec: float = 1.0,
    stride_sec: float | None = None,
) -> dict[str, object]:
    """Score anomalous windows using feature-wise robust z-scores."""
    series = window_feature_series(data, sample_rate_hz, window_sec=window_sec, stride_sec=stride_sec)
    rows = list(series["features"])
    times = list(series["time_sec"])
    if len(rows) < 3:
        return {
            "window_count": len(rows),
            "robust_anomaly_score": 0.0,
            "hampel_outlier_ratio": 0.0,
            "top_anomalous_windows": [],
            "feature_scores": {},
        }
    feature_scores: dict[str, float] = {}
    per_window_scores = np.zeros(len(rows), dtype=float)
    for feature in DEFAULT_FEATURES:
        values = _feature_column(rows, feature)
        median = float(np.median(values))
        scale = robust_scale(values)
        if scale <= 1e-12:
            z = np.zeros_like(values)
        else:
            z = np.abs(values - median) / scale
        feature_scores[feature] = float(np.max(z))
        per_window_scores = np.maximum(per_window_scores, z)
    order = np.argsort(per_window_scores)[::-1][:5]
    top = [
        {"window_index": int(idx), "time_sec": float(times[int(idx)]), "score": float(per_window_scores[int(idx)])}
        for idx in order
        if per_window_scores[int(idx)] > 0.0
    ]
    score = float(np.max(per_window_scores))
    score_p95 = float(np.percentile(per_window_scores, 95))
    outlier_ratio = float(np.mean(per_window_scores >= 3.0))
    return {
        "window_count": len(rows),
        "window_size": series["window_size"],
        "stride_size": series["stride_size"],
        "robust_anomaly_score": score,
        "robust_anomaly_score_p95": score_p95,
        "hampel_outlier_ratio": outlier_ratio,
        "top_anomalous_windows": top,
        "feature_scores": feature_scores,
    }


def change_point_summary(
    data: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    window_sec: float = 1.0,
    stride_sec: float | None = None,
    feature: str = "rms",
    min_windows_each_side: int = 3,
) -> dict[str, object]:
    """Find the strongest mean-shift candidate in a windowed feature series."""
    series = window_feature_series(data, sample_rate_hz, window_sec=window_sec, stride_sec=stride_sec)
    rows = list(series["features"])
    times = list(series["time_sec"])
    values = _feature_column(rows, feature)
    min_side = max(int(min_windows_each_side), 1)
    if values.size < min_side * 2 + 1:
        return {
            "feature": feature,
            "change_detected": False,
            "change_point_time_sec": None,
            "change_score": 0.0,
            "pre_mean": None,
            "post_mean": None,
            "window_count": int(values.size),
        }
    scores: list[float] = []
    for split in range(min_side, values.size - min_side + 1):
        pre = values[:split]
        post = values[split:]
        pre_mean = float(np.mean(pre))
        post_mean = float(np.mean(post))
        within_scale = max(robust_scale(pre), robust_scale(post))
        amplitude_floor = 0.05 * max(abs(pre_mean), abs(post_mean), 1.0)
        scale = max(within_scale, amplitude_floor, 1e-9)
        scores.append(float(abs(post_mean - pre_mean) / scale))
    best_offset = int(np.argmax(scores))
    best_split = best_offset + min_side
    best_score = float(scores[best_offset])
    pre_mean = float(np.mean(values[:best_split]))
    post_mean = float(np.mean(values[best_split:]))
    change_time = float(times[best_split]) if best_split < len(times) else float(times[-1])
    return {
        "feature": feature,
        "change_detected": bool(best_score >= 3.0),
        "change_point_time_sec": change_time,
        "change_score": best_score,
        "pre_mean": pre_mean,
        "post_mean": post_mean,
        "relative_shift": float((post_mean - pre_mean) / max(abs(pre_mean), 1e-9)),
        "window_count": int(values.size),
    }


def trend_summary(
    data: np.ndarray | Iterable[float],
    sample_rate_hz: float,
    *,
    window_sec: float = 1.0,
    stride_sec: float | None = None,
) -> dict[str, object]:
    """Summarize feature trends across ordered windows."""
    series = window_feature_series(data, sample_rate_hz, window_sec=window_sec, stride_sec=stride_sec)
    rows = list(series["features"])
    times = np.asarray(series["time_sec"], dtype=float)
    if len(rows) < 3:
        return {
            "window_count": len(rows),
            "rms_trend": {"direction": "insufficient_data", "slope_per_sec": 0.0},
            "kurtosis_trend": {"direction": "insufficient_data", "slope_per_sec": 0.0},
            "sideband_energy_trend": "not_computed",
            "alarm_trend": "insufficient_data",
        }
    x = times - float(times[0])
    if float(np.max(x)) <= 0.0:
        x = np.arange(len(rows), dtype=float)
    trend_details: dict[str, dict[str, float | str]] = {}
    composite_scores: list[float] = []
    for feature in ("rms", "kurtosis", "crest_factor"):
        values = _feature_column(rows, feature)
        slope = float(np.polyfit(x, values, deg=1)[0])
        start = float(values[0])
        end = float(values[-1])
        relative_change = float((end - start) / max(abs(start), 1e-9))
        scale = max(robust_scale(values), 1e-9)
        normalized_slope = float(slope * max(float(np.max(x)), 1.0) / scale)
        if normalized_slope > 1.5 and relative_change > 0.1:
            direction = "increasing"
        elif normalized_slope < -1.5 and relative_change < -0.1:
            direction = "decreasing"
        else:
            direction = "stable_or_mixed"
        trend_details[feature] = {
            "direction": direction,
            "slope_per_sec": slope,
            "relative_change": relative_change,
            "normalized_slope": normalized_slope,
        }
        if feature in {"rms", "kurtosis"}:
            composite_scores.append(normalized_slope)
    composite = float(np.mean(composite_scores)) if composite_scores else 0.0
    if composite > 2.0:
        alarm_trend = "increasing"
    elif composite < -2.0:
        alarm_trend = "decreasing"
    else:
        alarm_trend = "stable_or_mixed"
    return {
        "window_count": len(rows),
        "window_size": series["window_size"],
        "stride_size": series["stride_size"],
        "rms_trend": trend_details["rms"],
        "kurtosis_trend": trend_details["kurtosis"],
        "crest_factor_trend": trend_details["crest_factor"],
        "sideband_energy_trend": "not_computed",
        "alarm_trend": alarm_trend,
    }
