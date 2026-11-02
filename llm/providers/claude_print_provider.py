from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

from llm.base import LLMProvider, PermanentLLMProviderError
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse


class ClaudePrintProvider(LLMProvider):
    """Use the locally configured Claude Code CLI in one-shot print mode."""

    name = "claude"

    def __init__(self) -> None:
        self.command = os.getenv("CLAUDE_COMMAND", "claude")
        self.timeout_sec = float(
            os.getenv("CLAUDE_PRINT_TIMEOUT_SEC", os.getenv("ACPX_TIMEOUT_SEC", "480"))
        )
        # 决策 provider 不需要 Claude Code 自己执行仓库工具；业务工具由
        # AgenticController 调度。默认关闭可避免 Read/Grep/Glob 初始化拖慢/卡住。
        self.allowed_tools = os.getenv("CLAUDE_PRINT_ALLOWED_TOOLS", "")
        self.cwd = os.getenv("CLAUDE_PRINT_CWD", os.getenv("ACPX_CWD", ""))
        self.model = os.getenv(
            "CLAUDE_PRINT_MODEL",
            os.getenv("ACPX_CLAUDE_PRINT_MODEL", os.getenv("ACPX_MODEL", "")),
        )

    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        command = shutil.which(self.command)
        if not command:
            raise PermanentLLMProviderError(f"Claude command not found: {self.command}")

        system_parts = [m.content for m in request.messages if (m.role or "").lower() == "system"]
        user_parts = [m.content for m in request.messages if (m.role or "").lower() != "system"]
        system_prompt = "\n\n".join(p for p in system_parts if p)
        if system_prompt:
            system_prompt += (
                "\n\n输出要求: 直接输出最终答案; 要求 JSON 时只输出合法 JSON, "
                "不要额外说明或代码块围栏。诊断 ReAct JSON 必须按 system prompt 同时包含 "
                "thought 与 action；thought 是面向用户的可审计分析依据，应说明证据、"
                "不确定性和动作理由，但不要输出私有草稿或隐藏思维链。"
            )
        stdin_prompt = "\n\n".join(p for p in user_parts if p) or "(no user content)"

        cmd: list[str] = [command, "--print"]
        system_file: str | None = None
        if system_prompt:
            fh = tempfile.NamedTemporaryFile(
                "w",
                suffix=".txt",
                prefix="poc_system_prompt_",
                delete=False,
                encoding="utf-8",
            )
            fh.write(system_prompt)
            fh.close()
            system_file = fh.name
            cmd += ["--system-prompt-file", system_file]
        if self.model:
            cmd += ["--model", self.model]
        if self.allowed_tools:
            cmd += [
                "--allowed-tools",
                self.allowed_tools,
                "--dangerously-skip-permissions",
            ]

        try:
            proc = subprocess.run(
                cmd,
                input=stdin_prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_sec,
                cwd=self.cwd or None,
                check=False,
            )
        finally:
            if system_file:
                try:
                    os.unlink(system_file)
                except OSError:
                    pass

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            stdout_tail = (proc.stdout or "").strip()[-800:]
            message = (
                f"claude --print failed (exit {proc.returncode}): "
                f"stderr={stderr or '<empty>'}; stdout_tail={stdout_tail or '<empty>'}"
            )
            lowered = message.lower()
            if "not logged in" in lowered or "authentication" in lowered or "unauthorized" in lowered:
                raise PermanentLLMProviderError(message)
            raise ValueError(message)

        raw_text = (proc.stdout or "").strip()
        if not raw_text:
            raise ValueError("claude --print returned empty output")
        return LLMGenerateResponse(raw_text=raw_text, usage={})
