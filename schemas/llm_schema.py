from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class LLMMessage(BaseModel):
    role: str
    content: str


class LLMToolCall(BaseModel):
    """原生 tool-use 输出 (llm_provider修改方案 第 1 步)。

    支持 tools 的 provider (anthropic) 在模型返回 tool_use block 时填充本结构;
    不支持的 provider (claude/codex/deepseek/mock/local) 恒为 None, 调用方回落
    raw_text + parse_react 路径。
    """

    name: str
    args: dict[str, Any] = Field(default_factory=dict)


def _default_max_tokens() -> int:
    """PR 1.7: ``LLMGenerateRequest.max_tokens`` 默认值真读 ``configs/llm.yaml``。

    旧实现硬编码 512，导致 ``configs/llm.yaml`` 写的 4096 不生效，Anthropic
    Claude 等长输出 provider 容易触发截断 → JSON 解析失败。
    """
    try:
        from core.config import get_default_llm_max_tokens

        return get_default_llm_max_tokens()
    except Exception:
        return 4096


def _default_temperature() -> float:
    try:
        from core.config import get_default_llm_temperature

        return get_default_llm_temperature()
    except Exception:
        return 0.0


class LLMGenerateRequest(BaseModel):
    messages: list[LLMMessage] = Field(default_factory=list)
    temperature: float = Field(default_factory=_default_temperature)
    max_tokens: int = Field(default_factory=_default_max_tokens)
    response_format: str = "json"
    # 第 1 步 (可选, 向后兼容): Anthropic tool schema 形状
    # [{"name":..., "description":..., "input_schema": {...}}]。
    # 不支持 tools 的 provider 忽略本字段。
    tools: list[dict[str, Any]] | None = None


class LLMGenerateResponse(BaseModel):
    raw_text: str
    usage: dict[str, Any] = Field(default_factory=dict)
    # 第 1 步: 原生 tool-use 结果; None = 走 raw_text 解析路径。
    tool_call: LLMToolCall | None = None
    # 思考文本 (号池 beta 组合强制开思考; 审计用, 不参与决策解析)。
    thinking_text: str | None = None
