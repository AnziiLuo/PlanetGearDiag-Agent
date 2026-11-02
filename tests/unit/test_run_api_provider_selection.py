from __future__ import annotations

from scripts.run_api import _apply_llm_backend, _apply_reasoning_detail, _load_project_env
from schemas.agentic_schema import AgenticRunCreateRequest


def test_codex_backend_sets_native_codex_as_default(monkeypatch):
    monkeypatch.delenv("AGENTIC_DEFAULT_PROVIDER", raising=False)
    _apply_llm_backend("codex")
    assert AgenticRunCreateRequest(session_id="DS_test").provider == "codex"


def test_claude_backend_sets_claude_print_as_default(monkeypatch):
    monkeypatch.delenv("AGENTIC_DEFAULT_PROVIDER", raising=False)
    _apply_llm_backend("claude")
    assert AgenticRunCreateRequest(session_id="DS_test").provider == "claude"


def test_deepseek_backend_sets_deepseek_as_default(monkeypatch):
    monkeypatch.delenv("AGENTIC_DEFAULT_PROVIDER", raising=False)
    _apply_llm_backend("deepseek")
    assert AgenticRunCreateRequest(session_id="DS_test").provider == "deepseek"


def test_project_env_loads_deepseek_settings_without_overriding_shell(monkeypatch, tmp_path):
    import scripts.run_api as run_api

    (tmp_path / ".env").write_text(
        "DEEPSEEK_API_KEY=from-file\nDEEPSEEK_MODEL=deepseek-chat\n", encoding="utf-8"
    )
    monkeypatch.setattr(run_api, "ROOT", tmp_path)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "from-shell")
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)
    _load_project_env()
    assert __import__("os").environ["DEEPSEEK_API_KEY"] == "from-shell"
    assert __import__("os").environ["DEEPSEEK_MODEL"] == "deepseek-chat"


def test_legacy_acpx_default_is_normalized_to_claude(monkeypatch):
    monkeypatch.setenv("AGENTIC_DEFAULT_PROVIDER", "acpx")
    assert AgenticRunCreateRequest(session_id="DS_test").provider == "claude"


def test_reasoning_detail_switch_sets_environment(monkeypatch):
    monkeypatch.delenv("AGENTIC_REASONING_DETAIL", raising=False)
    _apply_reasoning_detail("detailed")
    assert __import__("os").environ["AGENTIC_REASONING_DETAIL"] == "detailed"


def test_invalid_reasoning_detail_falls_back_to_concise(monkeypatch):
    _apply_reasoning_detail("raw-chain")
    assert __import__("os").environ["AGENTIC_REASONING_DETAIL"] == "concise"
