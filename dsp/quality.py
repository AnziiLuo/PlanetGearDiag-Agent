"""阶段 2：信号底层质量度量（``dsp.quality``）。

本文件提供纯 numpy 函数，不接 DB / 对象存储；上层的 quality skill
（sampling_check / missing_value_check / saturation_check / noise_drift_estimator）
通过这些函数得到原始指标，再封装成 EvidenceObject + DataQualitySummary。

所有阈值定义集中在 ``configs/quality.yaml``；本模块只实现"如何算"。

阶段 4 PR 4.3：本文件原本硬编码的 ``0.01 / 0.999 / 0.5 / 1e-12 / 1.0`` 等
阈值改为从 ``configs/quality.yaml`` 读取（缺省值与历史一致）。
"""
from __future__ import annotations

import numpy as np

from core.config import get_quality_section
from core.numerical import safe_ratio


def compute_sampling_metrics(sample_count: int, sampling_rate_hz: float) -> dict[str, float | bool | str]:
    """采样率 / 时长 / 频率分辨率综合判定。

    判定规则：``duration_sec >= min_duration_sec`` 且 ``sampling_rate_hz > 0`` 才视为
    sufficient。``min_duration_sec`` 来自 ``configs/quality.yaml.sampling.min_duration_sec``
    （缺省 1.0）。
    """
    cfg = get_quality_section("sampling")
    min_duration_sec = float(cfg.get("min_duration_sec", 1.0)) if cfg else 1.0
    duration_sec = safe_ratio(sample_count, sampling_rate_hz)
    frequency_resolution_hz = safe_ratio(1.0, duration_sec, default=0.0)
    nyquist_hz = sampling_rate_hz / 2.0
    sufficient = duration_sec >= min_duration_sec and sampling_rate_hz > 0
    return {
        "sampling_rate_hz": sampling_rate_hz,
        "nyquist_hz": nyquist_hz,
        "frequency_resolution_hz": frequency_resolution_hz,
        "sampling_sufficient": sufficient,
        "quality_level": "good" if sufficient else "poor",
    }


def compute_missing_metrics(data: np.ndarray) -> dict[str, float | int | str]:
    """统计 NaN / Inf 占比。

    阶段 2 阈值（默认）：
    - 0 → good；
    - <fair_threshold → fair；
    - ≥fair_threshold → poor，应阻止后续 FFT/envelope 直接处理。

    ``fair_threshold`` 来自 ``configs/quality.yaml.missing_value.fair_threshold``
    （缺省 0.01）。``max_missing_ratio`` 是其遗留同义字段。
    """
    cfg = get_quality_section("missing_value")
    fair_threshold = float(cfg.get("fair_threshold", cfg.get("max_missing_ratio", 0.01))) if cfg else 0.01
    nan_count = int(np.isnan(data).sum())
    inf_count = int(np.isinf(data).sum())
    missing_ratio = safe_ratio(nan_count + inf_count, data.size)
    if missing_ratio == 0:
        quality = "good"
    elif missing_ratio < fair_threshold:
        quality = "fair"
    else:
        quality = "poor"
    return {
        "missing_ratio": float(missing_ratio),
        "nan_count": nan_count,
        "inf_count": inf_count,
        "quality_level": quality,
    }


def compute_saturation_metrics(data: np.ndarray) -> dict[str, float | bool | str]:
    """饱和 / 削顶 / 死值检测。

    简化逻辑：
    1. 取 ``|x|`` 的 max 作为参考幅值；
    2. 接近该幅值 ``near_max_pct`` 倍的样本占比 = clipping_ratio；
    3. 相邻样本几乎相等的占比 = flatline_ratio；
    4. clipping_ratio > ``clipping_ratio_threshold`` 或 flatline_ratio
       > ``flatline_ratio_threshold`` → ``saturation_flag=True``。

    所有阈值由 ``configs/quality.yaml.saturation`` 提供，缺省值：
    near_max_pct=0.999 / clipping_ratio_threshold=0.01 / flatline_ratio_threshold=0.5
    / edge_tolerance=1e-12。

    注意：对极小信号（max_abs == 0）默认返回 flatline_ratio=1，避免误把全零视为 OK。
    """
    cfg = get_quality_section("saturation")
    near_max_pct = float(cfg.get("near_max_pct", 0.999)) if cfg else 0.999
    clipping_threshold = float(cfg.get("clipping_ratio_threshold", 0.01)) if cfg else 0.01
    flatline_threshold = float(cfg.get("flatline_ratio_threshold", 0.5)) if cfg else 0.5
    edge_tolerance = float(cfg.get("edge_tolerance", 1.0e-12)) if cfg else 1.0e-12
    finite = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)
    max_abs = float(np.max(np.abs(finite))) if finite.size else 0.0
    if max_abs == 0:
        clipping_ratio = 0.0
        flatline_ratio = 1.0
    else:
        clipping_ratio = float(np.mean(np.abs(finite) >= max_abs * near_max_pct))
        flatline_ratio = (
            float(np.mean(np.abs(np.diff(finite, axis=0)) < edge_tolerance))
            if finite.shape[0] > 1
            else 1.0
        )
    saturation = clipping_ratio > clipping_threshold or flatline_ratio > flatline_threshold
    quality = "poor" if saturation else "good"
    return {
        "saturation_flag": saturation,
        "clipping_ratio_max": clipping_ratio,
        "flatline_ratio": flatline_ratio,
        "quality_level": quality,
    }


def estimate_noise_and_drift(data: np.ndarray) -> dict[str, float]:
    """估计噪声底 / 漂移幅度。

    阶段 2 不做去噪，只输出"通道均值最大绝对值"和"通道标准差最大值"
    作为粗略指标。后续 stage 5+ 会有更复杂的 noise_drift_estimator，比如基于
    PSD 的工频干扰检测。
    """
    finite = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)
    channel_mean = np.mean(finite, axis=0)
    channel_std = np.std(finite, axis=0)
    return {
        "mean_abs_max": float(np.max(np.abs(channel_mean))) if channel_mean.size else 0.0,
        "std_max": float(np.max(channel_std)) if channel_std.size else 0.0,
    }
