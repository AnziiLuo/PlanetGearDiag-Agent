"""阶段 2：转速 / 键相信号质量评估（``dsp.tachometer``）。

阶段 2 简化策略：
- 没 record / rpm 序列空 → ``available=False``；
- 序列含 NaN / Inf → ``poor`` 并附带 warning；
- 否则 ``good``。

完整规划中还会校验 pulse_count、jitter_score、与振动信号时间轴对齐情况，
这些会在阶段 3+ 做更细致的实现。

PR 1.5 补充字段：
- ``phase_curve_available``：阶次域 / TSA 调度阻塞门控信号；阶段 2 简化等价于
  ``available and quality_level == "good"``，未来可融合 jitter / pulse_count 一同判断；
- ``mean_rpm``：``OrderParameterBuilder`` 用作低速场景下降低 samples_per_revolution 的
  辅助阈值。
"""
from __future__ import annotations

import numpy as np

from schemas.tachometer_schema import TachometerRecord


def evaluate_tachometer(record: TachometerRecord | None) -> dict[str, object]:
    """评估 tachometer 是否可用作阶次域 / TSA 分析的速度参考。"""
    if record is None or not record.rpm_series:
        return {
            "available": False,
            "quality_level": "unknown",
            "sample_count": 0,
            "warnings": ["No tachometer record available."],
            "phase_curve_available": False,
            "mean_rpm": 0.0,
        }
    rpm = np.asarray(record.rpm_series, dtype=float)
    warnings: list[str] = []
    # 任何 NaN / Inf 都视为传感器异常 —— 阶段 2 不做插值或滤波。
    if np.isnan(rpm).any() or np.isinf(rpm).any():
        warnings.append("Tachometer contains invalid values.")
    quality = "good" if not warnings else "poor"
    # mean_rpm 取绝对值均值；阶段 2 不区分正反转。
    finite_mask = np.isfinite(rpm)
    mean_rpm = float(np.mean(np.abs(rpm[finite_mask]))) if finite_mask.any() else 0.0
    # 阶段 2 简化：only 当 tachometer 可用且没有 invalid values 时认为相位曲线可用。
    phase_curve_available = quality == "good"
    return {
        "available": True,
        "quality_level": quality,
        "sample_count": int(rpm.size),
        "warnings": warnings,
        "phase_curve_available": phase_curve_available,
        "mean_rpm": mean_rpm,
    }
