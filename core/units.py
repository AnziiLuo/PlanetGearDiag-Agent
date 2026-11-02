"""阶段 2：转速单位换算（``core.units``）。

阶段 2 的契约：内部统一使用 Hz（revolution per second）；只在 *输入边界*
和 *UI 展示* 时允许 rpm。原因：
- 公式（Willis、GMF、阶次）都是基于 rad/s 或 Hz 推导，单位不一致会引入隐藏 bug；
- 调试时 Hz / rpm 混用会让 evidence.observed 字段含义不清。

支持的速度单位：``hz``、``rpm``。其他（rad/s、deg/s）等到后续阶段需要时再加。
"""
from __future__ import annotations


def speed_to_hz(value: float, unit: str) -> float:
    """把任意支持的单位换算为 Hz。

    - ``hz``：原值返回；
    - ``rpm``：除以 60；
    - 其他：直接抛 ``ValueError``，避免静默错误。
    """
    normalized = unit.lower()
    if normalized == "hz":
        return value
    if normalized == "rpm":
        return value / 60.0
    raise ValueError(f"unsupported speed unit: {unit}")


def speed_to_rpm(value_hz: float) -> float:
    """从 Hz 反推 rpm（仅做 *60，便于 UI / 报告展示）。"""
    return value_hz * 60.0
