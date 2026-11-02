from __future__ import annotations

import inspect
import logging
import os
import time
from pathlib import Path

from llm.base import LLMProvider
from llm.providers.anthropic_provider import AnthropicProvider
from llm.providers.claude_print_provider import ClaudePrintProvider
from llm.providers.codex_provider import CodexProvider
from llm.providers.deepseek_provider import DeepSeekProvider
from llm.providers.local_provider import LocalProvider
from llm.providers.mock_provider import MockLLMProvider
from llm.providers.openai_provider import OpenAIProvider
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse

_call_logger = logging.getLogger("llm.calls")


def _ensure_file_handler() -> None:
    """把 ``llm.calls`` logger 同时写到 ``logs/llm_calls.log``。

    设计：
    - 默认开启；要关掉走 ``LLM_LOG_DISABLE=1``（同时禁用 wrapper 与文件落盘）；
    - 路径可用 env ``LLM_LOG_FILE`` 覆盖；
    - 该函数被多次调用安全：handler 加过一次后不再重复加（按 attribute 标记防抖）。
    """
    if getattr(_call_logger, "_file_handler_attached", False):
        return
    log_path = Path(os.getenv("LLM_LOG_FILE", "logs/llm_calls.log"))
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setLevel(logging.INFO)
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        _call_logger.addHandler(fh)
        _call_logger.setLevel(logging.INFO)
        # 防止 root 重复打印（root 的 stdout handler 仍会从 propagate 拿到这条记录）
        _call_logger._file_handler_attached = True  # type: ignore[attr-defined]
    except OSError:
        # 如果目录不可写（CI 沙盒），就只走 stdout（root logger）
        pass


class LoggingProviderWrapper(LLMProvider):
    """每次 LLM 调用打印 prompt / response / latency / 调用方到 logger ``llm.calls``。

    立场
    ----
    用户排查"agent 到底问了 LLM 什么、LLM 怎么答的、是哪个 agent 触发的"。本包装层
    不修改任何 provider 实现，只在 ``generate`` 前后写 INFO 日志。要禁用，把环境
    变量 ``LLM_LOG_DISABLE=1`` 设上即可（CI / 大批量 e2e 时减小日志体积）。

    日志格式
    --------
    - 入口：``LLM_CALL_START provider=... caller=agents/xxx.py:nn messages=N``
    - 每条 prompt 单独 INFO 一行（带 role / 全文），方便 grep
    - 出口：``LLM_CALL_END provider=... caller=... latency_ms=... usage=...``
    - 异常：``LLM_CALL_ERROR`` + traceback
    """

    def __init__(self, inner: LLMProvider) -> None:
        self._inner = inner
        self.name = inner.name

    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        caller = self._infer_caller()
        _call_logger.info(
            "LLM_CALL_START provider=%s caller=%s messages=%d max_tokens=%d temperature=%.2f response_format=%s",
            self.name,
            caller,
            len(request.messages),
            request.max_tokens,
            request.temperature,
            request.response_format,
        )
        for i, msg in enumerate(request.messages):
            _call_logger.info(
                "  prompt[%d/%d][%s]:\n%s",
                i + 1,
                len(request.messages),
                msg.role,
                msg.content,
            )
        t0 = time.monotonic()
        try:
            resp = self._inner.generate(request)
        except Exception as exc:  # noqa: BLE001 — re-raised below; we only want to log
            dt_err = (time.monotonic() - t0) * 1000
            _call_logger.exception(
                "LLM_CALL_ERROR provider=%s caller=%s latency_ms=%.0f err=%s",
                self.name,
                caller,
                dt_err,
                exc,
            )
            raise
        dt = (time.monotonic() - t0) * 1000
        _call_logger.info(
            "LLM_CALL_END provider=%s caller=%s latency_ms=%.0f response_bytes=%d usage=%s",
            self.name,
            caller,
            dt,
            len(resp.raw_text),
            resp.usage,
        )
        _call_logger.info("  response:\n%s", resp.raw_text)
        return resp

    @staticmethod
    def _infer_caller() -> str:
        """从调用栈往上找第一个 ``agents/`` 下的帧，定位是哪个 agent 触发了本次 LLM 调用。

        跳过本文件、跳过 ``llm/`` 自身、跳过 ``__init__.py``。找不到时返回 ``unknown``
        以避免空字段干扰 grep。
        """
        for frame_info in inspect.stack()[1:]:
            fname = frame_info.filename
            if "/agents/" in fname and not fname.endswith("__init__.py"):
                rel = fname.split("/agents/")[-1]
                return f"agents/{rel}:{frame_info.lineno}"
        return "unknown"


def get_llm_provider(name: str) -> LLMProvider:
    provider_name = (name or "mock").lower()
    if provider_name == "mock":
        inner: LLMProvider = MockLLMProvider()
    elif provider_name == "openai":
        inner = OpenAIProvider()
    elif provider_name == "anthropic":
        inner = AnthropicProvider()
    elif provider_name == "deepseek":
        inner = DeepSeekProvider()
    elif provider_name == "local":
        inner = LocalProvider()
    elif provider_name in {"claude", "claude_print"}:
        inner = ClaudePrintProvider()
    elif provider_name == "acpx":
        # 兼容历史 agent_runs.provider='acpx'；不再启动 acpx 可执行程序，
        # 统一迁移到 Claude Code 的直接 print 模式。
        inner = ClaudePrintProvider()
    elif provider_name == "codex":
        inner = CodexProvider()
    else:
        raise ValueError(f"unsupported provider: {name}")

    if os.getenv("LLM_LOG_DISABLE", "").lower() in ("1", "true", "yes"):
        return inner
    _ensure_file_handler()
    return LoggingProviderWrapper(inner)
