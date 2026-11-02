"""阶段 3：包络分析结果 schema。

阶段 3 的 envelope_spectrum / squared_envelope_spectrum 在选定解调频带后
返回包络信号 + 包络谱 + 选用的频带。下游 evidence 必须显式记录
``selected_band``，否则 ToolSelector 无法回答"包络谱为何选这个频带"的问题。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from schemas.spectrum_schema import SpectrumResult


class EnvelopeAnalysisResult(BaseModel):
    """包络分析结果。

    - ``envelope_signal``：Hilbert 包络后的实数序列；阶段 3 之后会改写为
      仅返回长度 + artifact_uri 以避免 JSON 巨胖；
    - ``envelope_spectrum``：包络谱（FFT 后的幅值谱）；
    - ``selected_band``：``[low_hz, high_hz]``；空列表表示未选带（默认全带通）。
    """

    envelope_signal: list[float] = Field(default_factory=list)
    envelope_spectrum: SpectrumResult
    selected_band: list[float] = Field(default_factory=list)
