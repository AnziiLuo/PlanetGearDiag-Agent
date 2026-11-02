"""阶段 2：数值安全工具（core.numerical）。

阶段 2 的多个 dsp / quality 函数会做除法 / 比例 / 归一化。如果直接用 a / b
写法，遇到 b≈0 时会触发 ZeroDivisionError，导致整条 ToolCall 失败 ——
这与"阶段 2 必须容错地接收不完整数据"的契约冲突。

因此把"安全比值"集中到本模块，规则：
- abs(denominator) < 1e-12 → 返回 default（默认 0.0）；
- 否则按普通除法返回结果。

注意：本工具只防"崩溃"，不替代上游对零分母情境的语义判断。例如
order_reference_builder 在 input_speed_hz == 0 时应直接返回空 list，
而不是依赖 safe_ratio 默默返回 0。
"""
from __future__ import annotations


def safe_ratio(numerator: float, denominator: float, default: float = 0.0) -> float:
    """安全除法 —— 分母接近 0 时返回 default，避免 ZeroDivisionError。"""
    if abs(denominator) < 1e-12:
        return default
    return numerator / denominator
