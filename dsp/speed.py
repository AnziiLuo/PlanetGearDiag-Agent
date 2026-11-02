"""阶段 2：转速波动评估（``dsp.speed``）。

仅基于 ``TachometerRecord`` 给出 ``constant_or_low_variation`` / ``variable_speed``
/ ``unknown`` 三种等级，并补充 warnings。阶次域工具会读取该结果作为前置条件。

PR 1.5 补充字段（供 ``parameterization`` 层消费）：
- ``mean_rpm``：``OrderParameterBuilder`` 在低速场景下降低 samples_per_revolution；
- ``is_variable_speed``：``SpectralParameterBuilder._infer_tolerance`` 的 5% 分档信号；
- ``variation_percent``：相同函数的 1% 分档信号。

阶段 4 PR 4.3：5% 分档阈值改由 ``configs/quality.yaml.speed_variation.constant_threshold_ratio``
提供，缺省值仍为 0.05（与历史一致）。
"""
from __future__ import annotations

import numpy as np

from core.config import get_quality_section
from core.numerical import safe_ratio
from schemas.tachometer_schema import TachometerRecord


def evaluate_speed_variation(record: TachometerRecord | None) -> dict[str, object]:
    """计算速度波动比（``std/mean``），按阈值 5% 分档。

    没有 tachometer 时直接返回 ``unknown`` —— 阶段 2 严禁在无实测速度时
    "假装稳速"，因为后续 ToolSelector 会基于此决定能否信任普通 FFT。
    """
    if record is None or not record.rpm_series:
        return {
            "source": "nominal",
            "speed_condition": "unknown",
            "variation_ratio": None,
            "warnings": ["No tachometer or rpm curve available; actual speed variation cannot be verified."],
            "mean_rpm": 0.0,
            "is_variable_speed": False,
            "variation_percent": 0.0,
        }
    cfg = get_quality_section("speed_variation")
    constant_threshold_ratio = float(cfg.get("constant_threshold_ratio", 0.05)) if cfg else 0.05
    rpm = np.asarray(record.rpm_series, dtype=float)
    mean_val = float(np.mean(np.abs(rpm)))
    ratio = safe_ratio(float(np.std(rpm)), mean_val, default=0.0)
    # 阈值由 configs/quality.yaml.speed_variation.constant_threshold_ratio 提供。
    condition = "constant_or_low_variation" if ratio < constant_threshold_ratio else "variable_speed"
    warnings = (
        []
        if condition == "constant_or_low_variation"
        else ["Speed variation suggests order-domain methods may be preferred."]
    )
    return {
        "source": "tachometer",
        "speed_condition": condition,
        "variation_ratio": ratio,
        "warnings": warnings,
        "mean_rpm": mean_val,
        "is_variable_speed": condition == "variable_speed",
        "variation_percent": float(ratio) * 100.0,
    }
