"""LLM provider schema, minimal Anthropic placeholder and controller contracts."""
from __future__ import annotations

import json

import httpx
import pytest

from agents._controller_tool_schemas import CONTROLLER_TOOL_NAMES, build_controller_tools
from llm.providers.anthropic_provider import AnthropicProvider
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse, LLMMessage, LLMToolCall


def test_request_tools_optional_and_response_tool_call_default_none():
    req = LLMGenerateRequest(messages=[LLMMessage(role="user", content="hi")])
    assert req.tools is None
    resp = LLMGenerateResponse(raw_text="ok")
    assert resp.tool_call is None and resp.thinking_text is None
    resp2 = LLMGenerateResponse(
        raw_text="", tool_call=LLMToolCall(name="call_skill", args={"name": "welch_psd"})
    )
    assert resp2.tool_call.name == "call_skill"


def test_usage_accepts_nested_fields():
    resp = LLMGenerateResponse(
        raw_text="ok",
        usage={"input_tokens": 6, "service_tier": "standard"},
    )
    assert resp.usage["service_tier"] == "standard"


def test_anthropic_provider_uses_simple_standard_configuration(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-test")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.example.com/v1/")
    provider = AnthropicProvider()

    assert provider.api_key == "sk-test"
    assert provider.model == "claude-test"
    assert provider.base_url == "https://api.example.com/v1"
    assert not hasattr(provider, "gateway_compat")
    assert not hasattr(provider, "auth_token")
    assert not hasattr(provider, "max_retries")


def test_anthropic_provider_posts_standard_messages_request(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-test")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.example.com/v1")
    captured: dict[str, object] = {}

    def fake_post(self, url, headers=None, content=None):  # noqa: ANN001
        captured.update(url=url, headers=headers, payload=json.loads(content))
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "content": [{"type": "text", "text": "{\"action\":{\"name\":\"read_blackboard\",\"args\":{}}}"}],
                "usage": {"input_tokens": 10, "output_tokens": 5},
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    response = AnthropicProvider().generate(
        LLMGenerateRequest(
            messages=[
                LLMMessage(role="system", content="system prompt"),
                LLMMessage(role="user", content="user prompt"),
            ],
            temperature=0.2,
            max_tokens=900,
            tools=[{"name": "ignored_by_placeholder"}],
        )
    )

    assert captured["url"] == "https://api.example.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "sk-test"
    assert captured["payload"] == {
        "model": "claude-test",
        "messages": [{"role": "user", "content": "user prompt"}],
        "temperature": 0.2,
        "max_tokens": 900,
        "system": "system prompt",
    }
    assert response.raw_text.startswith('{"action"')
    assert response.usage == {"input_tokens": 10, "output_tokens": 5}
    assert response.tool_call is None and response.thinking_text is None


def test_anthropic_provider_requires_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY is not set"):
        AnthropicProvider().generate(
            LLMGenerateRequest(messages=[LLMMessage(role="user", content="ping")])
        )


def test_controller_tool_names_match_dispatch():
    """schema 单一来源与 _dispatch 分支不得漂移 (I2/E8 同型)。"""
    import inspect

    from agents.agentic_controller import AgenticController

    src = inspect.getsource(AgenticController._dispatch)
    for name in CONTROLLER_TOOL_NAMES:
        assert f'"{name}"' in src, f"_dispatch 缺少工具分支: {name}"


def test_build_controller_tools_shapes():
    tools = build_controller_tools()
    assert len(tools) == len(CONTROLLER_TOOL_NAMES)
    for tool in tools:
        assert tool["input_schema"]["type"] == "object"
        assert tool["description"]


class _ReadOnlyStub:
    """只挂受控只读工具所需的属性，复用真实方法。"""

    def __init__(self, root):
        self._project_root = root

    from agents.agentic_controller import AgenticController as _AC

    _READONLY_SKIP_DIRS = _AC._READONLY_SKIP_DIRS
    _resolve_in_project = _AC._resolve_in_project
    _iter_project_files = _AC._iter_project_files
    _tool_read_file = _AC._tool_read_file
    _tool_grep_source = _AC._tool_grep_source
    _tool_glob_files = _AC._tool_glob_files


def test_readonly_tools_whitelist_and_truncate(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text(
        "alpha = 1\nraise ValueError('boom')\n", encoding="utf-8"
    )
    stub = _ReadOnlyStub(tmp_path.resolve())
    out = stub._tool_read_file({"file_path": "pkg/mod.py"})
    assert out["status"] == "ok" and "boom" in out["content"]
    assert stub._tool_read_file({"file_path": "C:/Windows/win.ini"})["status"] == "denied"
    assert stub._tool_read_file({"file_path": "../outside.txt"})["status"] == "denied"
    grep_result = stub._tool_grep_source({"pattern": r"raise ValueError", "glob": "*.py"})
    assert grep_result["status"] == "ok"
    assert grep_result["matches"][0]["file"].endswith("mod.py")
    files = stub._tool_glob_files({"pattern": "pkg/*.py"})
    assert files["count"] == 1


def test_tool_call_branch_uses_public_text_not_private_thinking():
    from agents.agentic_controller import _tool_call_decision_summary

    response = LLMGenerateResponse(
        raw_text="先读取黑板，确认已有证据、理论参照和候选假设，再选择增量分析。",
        tool_call=LLMToolCall(name="read_blackboard", args={}),
        thinking_text="private provider thinking must not be exposed",
    )
    action = {"name": response.tool_call.name, "args": response.tool_call.args}
    summary = _tool_call_decision_summary(
        raw_text=response.raw_text,
        action=action,
        detail="concise",
        max_chars=1000,
    )
    assert summary.startswith("先读取黑板")
    assert "private provider thinking" not in summary
