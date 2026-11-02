"""阶段 2：基础统计特征（``dsp.statistics``）。

提供 mean / std / rms / peak / crest_factor / kurtosis 等"无量纲"特征，
供阶段 2 的 quality skill 与阶段 3+ 的 time_domain skill 共同复用。

阶段 2 的立场：
- 这些特征 *不是* 故障证据；它们只是用于平稳性 / 饱和检测 / segment ranking 的
  中间量；
- 凡是 NaN/Inf 的样本一律先用 ``nan_to_num`` 清零再计算，避免特征数值随机化。
"""
from __future__ import annotations

import numpy as np


def basic_statistics(data: np.ndarray) -> dict[str, float]:
    """返回 mean / std / rms 三件套（最常用，单独抽出便于复用）。"""
    finite = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)
    return {
        "mean": float(np.mean(finite)),
        "std": float(np.std(finite)),
        "rms": float(np.sqrt(np.mean(np.square(finite)))),
    }


def statistical_features(data: np.ndarray) -> dict[str, float]:
    """返回完整 6 项时域特征：mean/std/rms/peak/crest_factor/kurtosis。

    阶段 2 仅在 segment_ranker / saturation_check 中使用其中部分；阶段 3+ 的
    time_domain skill 会消费完整特征向量。
    """
    finite = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)
    mean = float(np.mean(finite))
    std = float(np.std(finite))
    rms = float(np.sqrt(np.mean(np.square(finite))))
    peak = float(np.max(np.abs(finite))) if finite.size else 0.0
    # crest_factor = peak / rms；rms=0 时归零，避免 ZeroDivision
    crest_factor = peak / rms if rms else 0.0
    # kurtosis = E[(x-mean)^4] / std^4；std=0 时分母加 1e-12 防爆
    kurtosis = float(np.mean((finite - mean) ** 4) / (std**4 + 1e-12)) if finite.size else 0.0
    return {
        "mean": mean,
        "std": std,
        "rms": rms,
        "peak": peak,
        "crest_factor": crest_factor,
        "kurtosis": kurtosis,
    }


def higher_order_gear_metrics(residual: np.ndarray, baseline_variance: float | None = None) -> dict[str, float | None]:
    """齿轮残差 / 差分信号的高阶矩指标（Vecer et al. 2005, "Condition Indicators..."）。

    应在 *残差信号*（TSA 去除规则啮合成分后）上计算，对局部齿面缺陷的间歇冲击敏感；
    在原始信号上计算时只是粗近似（应在调用方 limitations 说明）。

    - ``fm4`` = 残差四阶矩归一（差分信号峭度）：健康≈3，局部故障显著>3；
    - ``m6a`` = 六阶矩 / variance^3（比 FM4 更突出稀疏强冲击）；
    - ``m8a`` = 八阶矩 / variance^4；
    - ``na4`` = 四阶矩 / (基线方差)^2：仅在给定 ``baseline_variance`` 时计算，
      无基线时**不臆造**，返回 None（避免"声称却不算"）。
    """
    finite = np.nan_to_num(np.asarray(residual, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    if finite.size == 0:
        return {"fm4": 0.0, "m6a": 0.0, "m8a": 0.0, "na4": None}
    dev = finite - float(np.mean(finite))
    m2 = float(np.mean(dev**2)) + 1e-12
    fm4 = float(np.mean(dev**4) / (m2**2))
    m6a = float(np.mean(dev**6) / (m2**3))
    m8a = float(np.mean(dev**8) / (m2**4))
    na4: float | None = None
    if baseline_variance is not None and baseline_variance > 0:
        na4 = float(np.mean(dev**4) / (baseline_variance**2))
    return {"fm4": fm4, "m6a": m6a, "m8a": m8a, "na4": na4}


def sliding_rms(data: np.ndarray, window_size: int) -> list[float]:
    """非重叠滑窗 RMS（供平稳性 / segment ranker 使用）。

    阶段 2 不做重叠以节省 IO；阶段 3+ 的 STFT 等会自带 overlap 配置。
    """
    if window_size <= 0:
        raise ValueError("window_size must be > 0")
    values: list[float] = []
    for start in range(0, max(data.size - window_size + 1, 1), window_size):
        chunk = data[start : start + window_size]
        if chunk.size == 0:
            continue
        values.append(float(np.sqrt(np.mean(np.square(chunk)))))
    return values
