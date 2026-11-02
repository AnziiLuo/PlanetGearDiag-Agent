"""阶段 3：TSA（时同步平均）（``dsp.tsa``）。

阶段 3 简化版 shaft TSA：

1. 把信号 reshape 为 ``(cycle_count, samples_per_cycle)``；
2. 沿 axis=0 求平均得到 ``averaged_signal``；
3. 残差 = 原始 - 平均（broadcasted）。

阶段 3 立场：
- 行星齿轮专用 planetary TSA（vibration separation）属于阶段 5+；
- ``cycle_count < 2`` → 返回 cycle_count=0 的占位结果，由上游 evidence 降权；
- ``samples_per_cycle`` 必须由调用方根据同步参考显式给出。
"""
from __future__ import annotations

import numpy as np

from schemas.tsa_schema import TSAResult


def shaft_tsa(signal: np.ndarray, samples_per_cycle: int) -> TSAResult:
    """简化版 shaft TSA。

    - 总周期数 = ``len(signal) // samples_per_cycle``；
    - 不足 1 个周期 → 返回空 TSAResult；
    - 残差 = trimmed - tile(averaged)。
    """
    cycle_count = signal.size // samples_per_cycle
    trimmed = signal[: cycle_count * samples_per_cycle]
    if cycle_count == 0:
        # 周期数不足 → 上游 evidence.confidence_hint 应降到 0.2 以下
        return TSAResult(reference_member="shaft", samples_per_cycle=samples_per_cycle, cycle_count=0)
    reshaped = trimmed.reshape(cycle_count, samples_per_cycle)
    averaged = np.mean(reshaped, axis=0)
    tiled_average = np.tile(averaged, cycle_count)
    residual = trimmed - tiled_average
    return TSAResult(
        reference_member="shaft",
        samples_per_cycle=samples_per_cycle,
        cycle_count=cycle_count,
        averaged_signal=averaged.tolist(),
        residual_signal=residual.tolist(),
    )
