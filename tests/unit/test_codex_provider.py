from __future__ import annotations

from types import SimpleNamespace

import pytest

import llm.providers.codex_provider as codex_provider_module
from llm.base import PermanentLLMProviderError
from llm.providers import get_llm_provider
from llm.providers.codex_provider import CodexProvider
from schemas.llm_schema import LLMGenerateRequest, LLMMessage


def _request() -> LLMGenerateRequest:
    return LLMGenerateRequest(
        messages=[
            LLMMessage(role="system", content="system prompt"),
            LLMMessage(role="user", content="user prompt"),
        ]
    )


def test_get_llm_provider_returns_codex_provider(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_LOG_DISABLE", "1")
    provider = get_llm_provider("codex")
    inner = getattr(provider, "_inner", provider)
    assert isinstance(inner, CodexProvider)


def test_codex_provider_is_independent_from_acpx_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ACPX_BACKEND", "claude")
    monkeypatch.setenv("ACPX_USE_CLAUDE_PRINT", "1")
    monkeypatch.setenv("CODEX_COMMAND", "codex-custom")

    provider = CodexProvider()

    assert provider.command == "codex-custom"
    assert not hasattr(provider, "backend")
    assert not hasattr(provider, "use_claude_print")


def test_codex_provider_build_prompt_requires_public_react_summary():
    prompt = CodexProvider._build_prompt(_request())
    assert "[SYSTEM]" in prompt
    assert "system prompt" in prompt
    assert "[USER]" in prompt
    assert "user prompt" in prompt
    assert "LLM decision provider" in prompt
    assert "Follow the most specific output contract" in prompt
    assert "auditable 'thought' decision summary" in prompt
    assert "hidden chain-of-thought" in prompt


def test_codex_provider_generate_uses_native_exec_and_parses_usage(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CODEX_COMMAND", "codex")
    monkeypatch.setenv("CODEX_MODEL", "gpt-test")
    monkeypatch.setenv("CODEX_CWD", "/tmp/project")
    monkeypatch.setenv("CODEX_SANDBOX", "read-only")
    monkeypatch.setattr(codex_provider_module.shutil, "which", lambda command: "/usr/bin/codex")

    captured: dict[str, object] = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return SimpleNamespace(
            returncode=0,
            stdout="\n".join(
                [
                    '{"type":"thread.started","thread_id":"T1"}',
                    '{"type":"item.completed","item":{"type":"agent_message","text":"{\\"action\\":{\\"name\\":\\"read_blackboard\\",\\"args\\":{}}}"}}',
                    '{"type":"error","message":"Reconnecting... 1/5"}',
                    '{"type":"item.completed","item":{"type":"agent_message","text":"{\\"action\\":{\\"name\\":\\"finalize\\",\\"args\\":{}}}"}}',
                    '{"type":"turn.completed","usage":{"input_tokens":100,"cached_input_tokens":80,"output_tokens":20,"reasoning_output_tokens":5}}',
                ]
            ),
            stderr="",
        )

    monkeypatch.setattr(codex_provider_module.subprocess, "run", fake_run)

    resp = CodexProvider().generate(_request())

    cmd = captured["cmd"]
    assert isinstance(cmd, list)
    assert cmd[:2] == ["/usr/bin/codex", "exec"]
    assert "--json" in cmd
    assert "--ephemeral" in cmd
    assert ["--sandbox", "read-only"] == cmd[cmd.index("--sandbox") : cmd.index("--sandbox") + 2]
    assert ["--cd", "/tmp/project"] == cmd[cmd.index("--cd") : cmd.index("--cd") + 2]
    assert ["--model", "gpt-test"] == cmd[cmd.index("--model") : cmd.index("--model") + 2]
    assert "--ignore-rules" in cmd
    assert cmd[-1] == "-"
    assert captured["kwargs"]["input"].startswith("[SYSTEM]\n")
    assert captured["kwargs"]["encoding"] == "utf-8"
    assert captured["kwargs"]["timeout"] == 480.0
    assert resp.raw_text == '{"action":{"name":"finalize","args":{}}}'
    assert resp.usage == {
        "input_tokens": 100,
        "cache_read_input_tokens": 80,
        "output_tokens": 20,
        "reasoning_output_tokens": 5,
        "retry_attempts": 1,
    }


def test_codex_provider_generate_raises_on_nonzero_exit(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(codex_provider_module.shutil, "which", lambda command: "/usr/bin/codex")

    def fake_run(cmd, **kwargs):
        return SimpleNamespace(returncode=2, stdout='{"type":"error","message":"boom"}', stderr="boom")

    monkeypatch.setattr(codex_provider_module.subprocess, "run", fake_run)

    with pytest.raises(ValueError, match="Codex request failed.*boom"):
        CodexProvider().generate(_request())


def test_codex_provider_missing_command_is_permanent(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(codex_provider_module.shutil, "which", lambda command: None)

    with pytest.raises(PermanentLLMProviderError, match="Codex command not found"):
        CodexProvider().generate(_request())
