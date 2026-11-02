"""阶段 3：信号分析结果与运行上下文 schema。

阶段 3 的所有信号处理 skill 共用同一套输入输出契约：

- ``SignalSelection``：诊断对象（哪个 signal、哪个通道、哪个分段）；
- ``AnalysisRunRequest``：``POST /api/analysis/run`` 的请求体；
- ``AnalysisResult``：每次 skill 运行落地到 ``analysis_results`` 表的记录；
- ``AnalysisRunResponse``：返回给调用方的最小汇总（tool_call_id +
  analysis_result_id + artifact_uris + peak_table_id + evidence_ids）。

阶段 3 立场：
- 大数组（spectrum / envelope）**不**写进数据库，只把 ``analysis_result_id`` /
  ``peak_table_id`` / ``artifact_ids`` 等指针落库；
- 每个 ``AnalysisResult.summary`` 仅存关键标量（peak_count、resolution、selected_band 等），
  让 trace 接口能快速汇总；
- ``signal_selection`` 必须显式给出 ``segment_id`` 优先于 ``start/end_sec``，
  阶段 2 推荐的 usable segment 通过此字段流入 stage 3 skill。
"""
from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class SignalSelection(BaseModel):
    """阶段 3 诊断对象选择。

    优先级：``segment_id > (start_sec, end_sec) > 整段信号``。

    ``channel_name`` 单通道信号下可缺省 —— ``SegmentReader`` 会自动取唯一通道；
    多通道信号缺省时仍会抛 ValueError 让调用方显式指定。
    """

    signal_id: str
    channel_name: str | None = None
    segment_id: str | None = None


class AnalysisResult(BaseModel):
    """单次 skill 运行的结果记录。

    持久化到 ``analysis_results`` 表；UI / trace 接口通过 ``analysis_result_id`` 查询。
    ``summary`` 字段仅存关键标量，避免大数组进 JSON。
    """

    analysis_result_id: str
    session_id: str
    signal_id: str
    skill_name: str
    diagnostic_question: str
    signal_selection: SignalSelection
    summary: dict[str, object] = Field(default_factory=dict)
    peak_table_id: str | None = None
    artifact_ids: list[str] = Field(default_factory=list)
    created_at: datetime | None = None


class AnalysisRunRequest(BaseModel):
    """``POST /api/analysis/run`` 请求体。

    ``parameters`` 是与 skill 相关的自由 dict（nperseg / overlap / band 等）；
    ``diagnostic_question`` 必须非空 —— 这条字段会写到 ToolCallRecord，
    用于回溯"为什么调用了这个 skill"。
    """

    session_id: str
    skill_name: str
    diagnostic_question: str
    signal_selection: SignalSelection
    parameters: dict[str, object] = Field(default_factory=dict)


class AnalysisRunResponse(BaseModel):
    """阶段 3 API 的最小响应：调用方只需要 4 个 ID 就能查询完整 trace。"""

    tool_call_id: str
    analysis_result_id: str
    status: str
    artifact_uris: list[str] = Field(default_factory=list)
    peak_table_id: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
