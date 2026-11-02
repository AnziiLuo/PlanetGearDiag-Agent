from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Any

from llm.base import LLMProvider, PermanentLLMProviderError
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse


def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class CodexProvider(LLMProvider):
    """Use the locally authenticated Codex CLI directly.

    The previous implementation routed through ``acpx codex exec``, which in
    turn spawned ``npx @zed-industries/codex-acp``.  That extra ACP layer added
    a long cold start and another failure surface.  Native ``codex exec``
    already supports stdin prompts, JSONL events, ephemeral sessions, usage
    reporting and a read-only sandbox, so no wrapper is needed.
    """

    name = "codex"

    def __init__(self) -> None:
        self.command = os.getenv("CODEX_COMMAND", "codex")
        self.timeout_sec = float(os.getenv("CODEX_TIMEOUT_SEC", "480"))
        self.cwd = os.getenv("CODEX_CWD", "")
        self.model = os.getenv("CODEX_MODEL", "")
        self.profile = os.getenv("CODEX_PROFILE", "")
        self.sandbox = os.getenv("CODEX_SANDBOX", "read-only")
        self.ephemeral = _env_flag("CODEX_EPHEMERAL", True)
        self.ignore_rules = _env_flag("CODEX_IGNORE_RULES", True)
        self.skip_git_repo_check = _env_flag("CODEX_SKIP_GIT_REPO_CHECK", True)

    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        command = shutil.which(self.command)
        if not command:
            raise PermanentLLMProviderError(f"Codex command not found: {self.command}")

        prompt = self._build_prompt(request)
        cmd = self._build_command(command)
        proc = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=self.timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            stdout_tail = (proc.stdout or "").strip()[-1200:]
            message = (
                f"Codex request failed (exit {proc.returncode}): "
                f"stderr={stderr or '<empty>'}; stdout_tail={stdout_tail or '<empty>'}"
            )
            lowered = message.lower()
            if "not logged in" in lowered or "authentication" in lowered or "unauthorized" in lowered:
                raise PermanentLLMProviderError(message)
            raise ValueError(message)

        raw_text, usage = self._extract_result(proc.stdout or "")
        if not raw_text.strip():
            raise ValueError(f"Codex returned no final agent message; stdout_tail={(proc.stdout or '')[-1200:]}")
        return LLMGenerateResponse(raw_text=raw_text, usage=usage)

    def _build_command(self, command: str) -> list[str]:
        cmd: list[str] = [command, "exec", "--json", "--color", "never"]
        if self.ephemeral:
            cmd.append("--ephemeral")
        if self.sandbox:
            cmd += ["--sandbox", self.sandbox]
        if self.cwd:
            cmd += ["--cd", self.cwd]
        if self.model:
            cmd += ["--model", self.model]
        if self.profile:
            cmd += ["--profile", self.profile]
        if self.ignore_rules:
            cmd.append("--ignore-rules")
        if self.skip_git_repo_check:
            cmd.append("--skip-git-repo-check")
        # ``-`` makes the initial instructions come from stdin.  This avoids
        # Windows cmd.exe's command-line length limit for the 8KB+ PoC prompt.
        cmd.append("-")
        return cmd

    @staticmethod
    def _build_prompt(request: LLMGenerateRequest) -> str:
        parts: list[str] = []
        for message in request.messages:
            role = (message.role or "user").upper()
            parts.append(f"[{role}]\n{message.content}")
        parts.append(
            "[INSTRUCTION]\n"
            "You are only an LLM decision provider for an existing diagnostic backend.\n"
            "Do not inspect files or run commands unless the prompt explicitly asks.\n"
            "Return only the final answer text. If JSON is requested, output exactly one valid JSON object "
            "with no Markdown fence or explanatory text. Diagnostic ReAct JSON must include both a public "
            "auditable 'thought' decision summary and 'action' as specified by the system prompt. The summary "
            "should explain evidence, uncertainty and action choice, but must not reveal private scratchpad or "
            "hidden chain-of-thought. Follow the most specific output contract in the prompt."
        )
        return "\n\n".join(parts)

    @staticmethod
    def _extract_result(stdout: str) -> tuple[str, dict[str, Any]]:
        """Extract the last agent message and normalized usage from Codex JSONL.

        Codex can emit a transient ``error`` event and then reconnect, producing
        more than one completed agent message.  The final completed message is
        authoritative; intermediate error events are counted for audit only.
        """
        messages: list[str] = []
        plain_lines: list[str] = []
        raw_usage: dict[str, Any] = {}
        reconnect_errors = 0

        for raw_line in stdout.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                plain_lines.append(line)
                continue
            if not isinstance(event, dict):
                continue

            event_type = event.get("type")
            if event_type == "item.completed":
                item = event.get("item")
                if isinstance(item, dict) and item.get("type") == "agent_message":
                    text = item.get("text")
                    if isinstance(text, str) and text.strip():
                        messages.append(text.strip())
            elif event_type == "turn.completed":
                candidate = event.get("usage")
                if isinstance(candidate, dict):
                    raw_usage = candidate
            elif event_type == "error":
                reconnect_errors += 1

        usage: dict[str, Any] = {}
        for source, target in (
            ("input_tokens", "input_tokens"),
            ("cached_input_tokens", "cache_read_input_tokens"),
            ("output_tokens", "output_tokens"),
            ("reasoning_output_tokens", "reasoning_output_tokens"),
        ):
            value = raw_usage.get(source)
            if isinstance(value, (int, float)):
                usage[target] = int(value)
        if reconnect_errors:
            usage["retry_attempts"] = reconnect_errors

        if messages:
            return messages[-1], usage
        return "\n".join(plain_lines).strip(), usage
