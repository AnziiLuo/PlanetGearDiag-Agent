"""阶段 3：阶次域分析结果 schema。

``OrderSpectrumResult`` 同时携带阶次谱（横轴 = 阶次）和重采样后的角域信号，
供后续 ``order_envelope_spectrum`` / TSA 直接复用。

阶段 3 关键约束：
- ``reference_member`` 必须显式给出（sun / carrier / ring / planet_spin），
  阶次结果不能与无参考的 Hz 谱混用；
- 阶次基准 = 输入件 nominal speed 或实测 tachometer 平均；缺速度参考时
  evidence.confidence_hint 必须降权。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from schemas.spectrum_schema import SpectrumResult


class OrderSpectrumResult(BaseModel):
    """阶次域分析结果。

    - ``reference_member``：阶次基准构件（必须明确，不能为 unknown）；
    - ``order_spectrum``：阶次谱（``x_unit="order"``）；
    - ``resampled_signal``：等角度采样后的角域信号；阶段 3 简化期保留全部样本，
      阶段 4+ 改为只返回 artifact_uri。
    """

    reference_member: str
    order_spectrum: SpectrumResult
    resampled_signal: list[float] = Field(default_factory=list)
