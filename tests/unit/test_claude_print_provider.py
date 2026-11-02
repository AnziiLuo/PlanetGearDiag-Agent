from __future__ import annotations

from types import SimpleNamespace

import pytest

import llm.providers.claude_print_provider as claude_module
from llm.base import PermanentLLMProviderError
from llm.providers import get_llm_provider
from llm.providers.claude_print_provider import ClaudePrintProvider
from schemas.llm_schema import LLMGenerateRequest, LLMMessage


def _request() -> LLMGenerateRequest:
    return LLMGenerateRequest(
        messages=[
            LLMMessage(role="system", content="system prompt"),
            LLMMessage(role="user", content="user prompt"),
        ]
    )


def test_claude_and_legacy_acpx_names_resolve_to_claude_print(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_LOG_DISABLE", "1")
    assert isinstance(get_llm_provider("claude"), ClaudePrintProvider)
    assert isinstance(get_llm_provider("acpx"), ClaudePrintProvider)


def test_claude_print_uses_system_file_and_user_stdin(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CLAUDE_PRINT_ALLOWED_TOOLS", "Read,Grep,Glob")
    monkeypatch.setenv("CLAUDE_PRINT_CWD", "/tmp/project")
    monkeypatch.setattr(claude_module.shutil, "which", lambda command: "/usr/bin/claude")
    captured: dict[str, object] = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        system_path = cmd[cmd.index("--system-prompt-file") + 1]
        with open(system_path, encoding="utf-8") as fh:
            captured["system_prompt"] = fh.read()
        return SimpleNamespace(returncode=0, stdout='{"action":{"name":"read_blackboard","args":{}}}', stderr="")

    monkeypatch.setattr(claude_module.subprocess, "run", fake_run)
    response = ClaudePrintProvider().generate(_request())

    cmd = captured["cmd"]
    assert cmd[:2] == ["/usr/bin/claude", "--print"]
    assert "--system-prompt-file" in cmd
    assert ["--allowed-tools", "Read,Grep,Glob"] == cmd[cmd.index("--allowed-tools") : cmd.index("--allowed-tools") + 2]
    assert "--dangerously-skip-permissions" in cmd
    assert captured["kwargs"]["input"] == "user prompt"
    assert captured["kwargs"]["cwd"] == "/tmp/project"
    assert "system prompt" in captured["system_prompt"]
    assert response.raw_text.startswith('{"action"')


def test_claude_print_missing_command_is_permanent(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(claude_module.shutil, "which", lambda command: None)
    with pytest.raises(PermanentLLMProviderError, match="Claude command not found"):
        ClaudePrintProvider().generate(_request())
