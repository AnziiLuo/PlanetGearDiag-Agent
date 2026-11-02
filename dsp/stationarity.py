"""阶段 2：平稳性估计（``dsp.stationarity``）。

实现思路：滑窗 RMS → 计算变异系数 ``cv = std/mean`` 作为 ``rms_variation_score``，
再据此把信号划分到 ``stationary`` / ``quasi_stationary`` / ``non_stationary``
三档，并给出推荐的分析域。

阈值（默认 0.1 / 0.3）写在 ``configs/quality.yaml.quality.stationarity``；
后续阶段可替换为更复杂的 spectral_variation_score（见《阶段二规划.md》10.5）。

阶段 4 PR 4.3：阈值 / 推荐分析域真接通到 ``configs/quality.yaml``，
不再硬编码于本文件。
"""
from __future__ import annotations

import numpy as np

from core.config import get_quality_section
from core.numerical import safe_ratio


def compute_stationarity(data: np.ndarray, sample_rate_hz: float, window_sec: float = 1.0) -> dict[str, object]:
    """对 ``data`` 计算平稳性等级。

    返回字典字段：
    - ``stationarity_level``：``stationary`` / ``quasi_stationary`` / ``non_stationary`` / ``unknown``；
    - ``rms_variation_score``：滑窗 RMS 的变异系数（无量纲）；
    - ``recommended_analysis_domain``：建议的后续分析域（仅作提示，非命令）。

    阶段 4 PR 4.3：``stationary_threshold`` / ``quasi_stationary_threshold`` /
    各档推荐分析域均从 ``configs/quality.yaml.quality.stationarity`` 读取，
    缺省值与历史一致（0.1 / 0.3）。

    边界情况：信号过短 / 样本不足 1 个完整窗口 → 返回 ``unknown`` 等级，
    并把推荐域降级为 ``time_domain``，避免后续 FFT 在过短数据上做出虚假频谱。
    """
    cfg = get_quality_section("stationarity")
    stationary_threshold = float(cfg.get("stationary_threshold", 0.1)) if cfg else 0.1
    quasi_threshold = float(cfg.get("quasi_stationary_threshold", 0.3)) if cfg else 0.3
    stationary_domains = list(cfg.get("stationary_domains", ["frequency_domain", "envelope_domain"])) if cfg else [
        "frequency_domain",
        "envelope_domain",
    ]
    quasi_domains = list(cfg.get("quasi_stationary_domains", ["frequency_domain", "envelope_domain"])) if cfg else [
        "frequency_domain",
        "envelope_domain",
    ]
    non_stationary_domains = list(cfg.get("non_stationary_domains", ["time_frequency_domain", "order_domain"])) if cfg else [
        "time_frequency_domain",
        "order_domain",
    ]

    window_size = max(int(sample_rate_hz * window_sec), 1)
    windows: list[float] = []
    # 用 step=window_size 的非重叠窗口；阶段 2 不做 overlap，节省 IO。
    for start in range(0, data.shape[0], window_size):
        chunk = data[start : start + window_size]
        if chunk.size == 0:
            continue
        windows.append(float(np.sqrt(np.mean(np.square(np.nan_to_num(chunk))))))
    if len(windows) < 2:
        return {
            "stationarity_level": "unknown",
            "rms_variation_score": 0.0,
            "recommended_analysis_domain": ["time_domain"],
        }
    mean_rms = float(np.mean(windows))
    variation = float(np.std(windows))
    score = safe_ratio(variation, mean_rms, default=0.0)
    # 三档划分：阈值由 yaml 提供，缺省与历史 0.1 / 0.3 一致
    if score < stationary_threshold:
        level = "stationary"
        domains = stationary_domains
    elif score < quasi_threshold:
        level = "quasi_stationary"
        domains = quasi_domains
    else:
        level = "non_stationary"
        domains = non_stationary_domains
    return {
        "stationarity_level": level,
        "rms_variation_score": score,
        "recommended_analysis_domain": domains,
    }
