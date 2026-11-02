"""阶段 2：跨 entity 校验工具（``core.validators``）。

集中放置那些"不属于单一 schema 但需要跨 schema 自洽"的检查，例如：
- 信号是否真的属于当前会话；
- 资产是否被会话引用过；
- 后续阶段会再加：参数计划是否覆盖必需 skill 等。

为什么不放进 Pydantic 模型 ``__init__`` ——这些校验需要 *运行时上下文*
（比如 session.signal_ids 列表），而 schema 模型应当 *无状态*。
"""
from __future__ import annotations


def ensure_session_signal(session_signal_ids: list[str], signal_id: str) -> None:
    """断言 ``signal_id`` 已经在 ``session.signal_ids`` 中。

    阶段 2 的 ContextAgent / QualityAgent / API 路由都会在执行前调用本函数，
    把"信号不属于会话"统一成 ``ValueError`` —— routes 层捕获后转 HTTP 400，
    避免下游 skill 看到错误信号 ID 时崩在 SQL 错误。
    """
    if signal_id not in session_signal_ids:
        raise ValueError(f"signal {signal_id} does not belong to session")
