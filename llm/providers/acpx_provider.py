from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

from llm.base import LLMProvider, PermanentLLMProviderError
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse


class ACPXProvider(LLMProvider):
    name = "acpx"

    def __init__(self, backend: str = "claude", use_backend_env: bool = True) -> None:
        self.backend = os.getenv("ACPX_BACKEND", backend) if use_backend_env else backend
        self.command = os.getenv("ACPX_COMMAND", "acpx")
        self.timeout_sec = float(os.getenv("ACPX_TIMEOUT_SEC", "480"))
        self.allowed_tools = os.getenv("ACPX_ALLOWED_TOOLS", "")
        self.cwd = os.getenv("ACPX_CWD", "")
        self.model = os.getenv("ACPX_MODEL", "")
        # 当 ACP 协议链 cold start 太慢 (60s+ 才到 LLM 调用), 切到 `claude --print`.
        # 跳过 acpx → claude-agent-acp wrapper, 实测 5-15s 即可返回.
        # 设 ACPX_USE_CLAUDE_PRINT=1 启用; 默认仍走 acpx 路径以兼容现有调用.
        self.use_claude_print = self.backend == "claude" and os.getenv(
            "ACPX_USE_CLAUDE_PRINT", ""
        ).lower() in ("1", "true", "yes")
        self.claude_command = os.getenv("CLAUDE_COMMAND", "claude")

    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        if self.use_claude_print:
            return self._generate_via_claude_print(request)

        command = shutil.which(self.command)
        if not command:
            raise PermanentLLMProviderError(f"ACPX command not found: {self.command}")

        prompt = self._build_prompt(request)
        cmd = self._build_acpx_command(command)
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
            stdout_tail = (proc.stdout or "").strip()[-800:]
            raise ValueError(
                f"ACPX request failed (exit {proc.returncode}): "
                f"stderr={stderr or '<empty>'}; stdout_tail={stdout_tail or '<empty>'}"
            )

        raw_text = self._extract_text(proc.stdout)
        if not raw_text.strip():
            raise ValueError("ACPX returned empty text output")
        return LLMGenerateResponse(raw_text=raw_text, usage={})

    def _build_acpx_command(self, command: str) -> list[str]:
        """Build an ACPX one-shot command that reads the prompt from stdin.

        npm-installed CLIs are launched through ``acpx.cmd`` on Windows, where
        putting the full prompt in argv hits cmd.exe's ~8191-character limit.
        ACPX 0.5.3 supports ``--file -`` for stdin on its exec subcommands, so
        prompt size no longer contributes to command-line length.
        """
        cmd: list[str] = [command, "--format", "json"]
        if self.cwd:
            cmd += ["--cwd", self.cwd]
        if self.model:
            cmd += ["--model", self.model]
        if self.allowed_tools:
            cmd += [
                "--allowed-tools", self.allowed_tools,
                "--approve-all",
                "--non-interactive-permissions", "deny",
            ]
        cmd += [self.backend, "exec", "--file", "-"]
        return cmd

    def _generate_via_claude_print(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        """跳过 acpx → ACP 协议链, 直接调 claude binary 的 print 模式.

        acpx 走 ``claude-agent-acp`` JSON-RPC wrapper, 每次 session 准备阶段要
        加载 skills/modes/configOptions/MCP, cold start 经常 60s+ 都还没开始
        调 LLM, 命中 timeout. 而 ``claude --print`` 直接进入 LLM 调用 (实测
        5-15s 完成), 是 PoC 模式下更靠谱的选择.

        ``--dangerously-skip-permissions`` 在非交互模式必须 — 否则碰到第一个
        写文件请求就卡在 permission prompt. ``--allowed-tools`` 已限定能调
        Read/Grep/Glob, 不能写文件, 所以这个 flag 安全.
        """
        command = shutil.which(self.claude_command)
        if not command:
            raise ValueError(f"claude binary not found: {self.claude_command}")

        # AUP 修复 (2026-07-08): 此前 _build_prompt 把 system 消息伪装成 "[SYSTEM]" 文本头
        # 塞进 stdin。改用 CLI 原生 --system-prompt-file 传 system 内容 —— 注意不能用
        # --system-prompt (argv): claude.CMD 经 cmd.exe 启动, 命令行上限 8191 字符,
        # PoC prompt ~8.5KB 必报"命令行太长"。stdin 只放纯 user 文本。
        system_parts = [m.content for m in request.messages if (m.role or "").lower() == "system"]
        user_parts = [m.content for m in request.messages if (m.role or "").lower() != "system"]
        system_prompt = "\n\n".join(p for p in system_parts if p)
        if system_prompt:
            system_prompt += "\n\n输出要求: 直接输出最终答案; 要求 JSON 时只输出合法 JSON, 不要额外说明或代码块围栏。"
        stdin_prompt = "\n\n".join(p for p in user_parts if p) or "(no user content)"

        cmd: list[str] = [command, "--print"]
        sp_file: str | None = None
        if system_prompt:
            fh = tempfile.NamedTemporaryFile(
                "w", suffix=".txt", prefix="poc_system_prompt_", delete=False, encoding="utf-8"
            )
            fh.write(system_prompt)
            fh.close()
            sp_file = fh.name
            cmd += ["--system-prompt-file", sp_file]
        # AUP 误判/限流时可用 ACPX_CLAUDE_PRINT_MODEL 切模型 (API 报错信息建议的手段);
        # 未设置时沿用 self.model (acpx 配置) 或 claude 默认模型。
        model = os.getenv("ACPX_CLAUDE_PRINT_MODEL") or self.model
        if model:
            cmd += ["--model", model]
        if self.allowed_tools:
            cmd += [
                "--allowed-tools", self.allowed_tools,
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
                check=False,
            )
        finally:
            if sp_file:
                try:
                    os.unlink(sp_file)
                except OSError:
                    pass
        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            stdout_tail = (proc.stdout or "").strip()[-800:]
            raise ValueError(
                f"claude --print failed (exit {proc.returncode}): "
                f"stderr={stderr or '<empty>'}; stdout_tail={stdout_tail or '<empty>'}"
            )

        raw_text = (proc.stdout or "").strip()
        if not raw_text:
            raise ValueError("claude --print returned empty output")
        return LLMGenerateResponse(raw_text=raw_text, usage={})

    @staticmethod
    def _build_prompt(request: LLMGenerateRequest) -> str:
        parts: list[str] = []
        for message in request.messages:
            role = (message.role or "user").upper()
            parts.append(f"[{role}]\n{message.content}")
        parts.append("[INSTRUCTION]\nReturn only the final answer text. If JSON is requested, output only valid JSON.")
        return "\n\n".join(parts)

    @staticmethod
    def _extract_text(stdout: str) -> str:
        """从 ``acpx --format json`` 的 stdout NDJSON 里抽出最终模型文字。

        兼容两种 ``acpx`` 后端格式：

        1. **ACP (Agent Client Protocol) jsonrpc** —— 例如本机
           ``@agentclientprotocol/claude-agent-acp`` v0.25.x。每行是一条
           ``{"jsonrpc":"2.0","method":"session/update","params":{...}}``，
           真实模型文字以多个 ``agent_message_chunk`` 形式分块到达，路径是
           ``params.update.content.text``。需要按出现顺序累计拼接。
        2. **扁平 NDJSON** —— 老式 acpx 后端 / 或简化适配器，每行直接是
           ``{"text": "..."}`` / ``{"message": {"content": "..."}}`` /
           ``{"output": "..."}`` 等。取最后一条非空字段作为 final text
           （与本 provider 阶段 1 行为一致，并被
           ``tests/unit/test_acpx_provider.py`` 覆盖）。

        优先尝试 ACP 累积；若一行 ACP chunk 都没有，再回退到扁平格式扫描。
        """
        chunk_texts: list[str] = []
        flat_final = ""
        for line in stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                # 非 JSON 行（极少见）兜底当 final text
                flat_final = line
                continue
            if not isinstance(event, dict):
                continue

            # ---- 路径 1：ACP jsonrpc agent_message_chunk ----
            params = event.get("params")
            if isinstance(params, dict):
                update = params.get("update")
                if isinstance(update, dict) and update.get("sessionUpdate") == "agent_message_chunk":
                    content = update.get("content")
                    if isinstance(content, dict) and content.get("type") == "text":
                        text_piece = content.get("text")
                        if isinstance(text_piece, str):
                            chunk_texts.append(text_piece)
                            continue

            # ---- 路径 2：扁平字段 ----
            for key in ("text", "content", "output", "final", "response"):
                value = event.get(key)
                if isinstance(value, str) and value.strip():
                    flat_final = value
            message = event.get("message")
            if isinstance(message, dict):
                for key in ("text", "content"):
                    value = message.get(key)
                    if isinstance(value, str) and value.strip():
                        flat_final = value

        if chunk_texts:
            return "".join(chunk_texts).strip()
        return flat_final.strip()
