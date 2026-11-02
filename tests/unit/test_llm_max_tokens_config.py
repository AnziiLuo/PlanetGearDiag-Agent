"""PR 1.7 regression: ``LLMGenerateRequest.max_tokens`` 默认值必须真读
``configs/llm.yaml`` 的 4096，而不是旧硬编码的 512。

修复前症状：configs/llm.yaml 写 max_tokens=4096，但 ``LLMGenerateRequest``
默认是 512 → Anthropic Claude 等长输出 provider 触发截断 → JSON 解析失败 →
fallback 到 rule-based 决策，影响诊断准确性。

修复后期望：
1. ``LLMGenerateRequest()`` 不传 max_tokens 时使用 yaml 中的值；
2. ``get_default_llm_max_tokens()`` 真读 yaml；
3. 几个 agent 直接构造 LLMGenerateRequest 不再被 512 默认截断。
"""

from __future__ import annotations

from core.config import (
    get_default_llm_max_tokens,
    get_default_llm_temperature,
    load_llm_config,
)
from schemas.llm_schema import LLMGenerateRequest, LLMMessage


def test_llm_yaml_loaded_with_max_tokens_4096():
    """configs/llm.yaml 必须真被 ``load_llm_config`` 读到。"""
    cfg = load_llm_config()
    assert isinstance(cfg, dict)
    providers = cfg.get("providers", {})
    # 至少 anthropic provider 配 max_tokens=4096
    assert providers.get("anthropic", {}).get("max_tokens") == 4096


def test_get_default_llm_max_tokens_returns_yaml_value():
    """``get_default_llm_max_tokens()`` 必须返回 yaml 中配置的值（不再是 512）。"""
    assert get_default_llm_max_tokens() == 4096
    # 显式 provider 也能命中
    assert get_default_llm_max_tokens("anthropic") == 4096
    assert get_default_llm_max_tokens("openai") == 4096


def test_get_default_llm_temperature_returns_yaml_value():
    assert get_default_llm_temperature() == 0.0


def test_llm_generate_request_default_max_tokens_no_longer_512():
    """``LLMGenerateRequest()`` 不传 max_tokens 时不再使用 512 硬编码。"""
    req = LLMGenerateRequest(messages=[LLMMessage(role="user", content="hi")])
    assert req.max_tokens != 512, (
        "LLMGenerateRequest.max_tokens default must be read from configs/llm.yaml, "
        "not the legacy 512 that caused Claude truncation."
    )
    assert req.max_tokens >= 4096


def test_llm_generate_request_explicit_override_still_wins():
    """显式传入 max_tokens 必须不被默认值覆盖。"""
    req = LLMGenerateRequest(
        messages=[LLMMessage(role="user", content="hi")],
        max_tokens=128,
    )
    assert req.max_tokens == 128
