"""``notebooklm-client`` Node CLI 的 Python 包装。

本模块只负责 *调用* 与 *解析*,不负责选 notebook、缓存、过滤等业务逻辑,
那些放在 ``notebook_manager`` / ``source_mapper`` / ``answer_cache`` 等模块中。

适配 ``notebooklm-client@0.2.0`` 的真实 CLI 协议
------------------------------------------------
0.2.0 与早期版本的关键差异(已通过 ``npx notebooklm-client <cmd> --help`` 核实):

1. **``--home`` 是全局 option**, 必须放在 subcommand 之前(而不是之后)。
2. **``diagnose`` 子命令不接受任何 flag**, 早期 client.py 给它附加 ``--transport`` /
   ``--home`` / ``--headless`` / ``--json`` 都会触发 ``unknown option``。
3. **``--json`` flag 在 0.2.0 不存在**; 输出本身就以 JSON 行 / 结构化文本给出,
   解析时尽力 ``json.loads``,失败回退到 ``{"raw": stdout}`` 让上层兜底。
4. **``chat`` 用 ``--source-ids <csv>``**(单个逗号分隔字符串), 而不是早期版本的
   多次 ``--source <id>``;空列表时**省略**该 flag, CLI 会默认使用 notebook 内全部
   sources(``default: all``)。
5. **``notebook create`` / ``source add`` / ``source delete``** 这些子命令在 0.2.0
   **不存在**。本 client 把对应方法改为抛 ``NotImplementedError``——业务层只能在
   NotebookLM 网页端预先建好 notebook 与 source,然后通过 ``shared_notebook_id``
   配置项把现成 ID 喂给系统。

设计要点
--------
1. **Runner 注入**: 默认 runner 是 ``subprocess.run``;单元测试中通过传入 fake runner
   绕过真实进程,这样 ``test_notebooklm_client.py`` 不依赖 Node 环境。
2. **错误分类**: 子进程返回非零退出码 → 检查 stderr 关键词,翻译成
   ``NotebookLMSessionExpired`` / ``NotebookLMRateLimited`` / ``NotebookLMNotInstalled`` /
   ``NotebookLMTimeout`` / 通用 ``NotebookLMError``;
3. **不重试**: 重试由调用方(``NotebookLMRAGBackend``)决定,client 保持纯净。

调用示例
--------
::

    client = NotebookLMClient(config)
    notebooks = client.list_notebooks()                # -> ``notebooklm list``
    chat = client.send_chat("nb-id-from-web", "Is envelope spectrum applicable?", [])
    # 空 source_ids => 用 notebook 内全部 sources
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from rag.backends.notebooklm.errors import (
    NotebookLMError,
    NotebookLMNotInstalled,
    NotebookLMRateLimited,
    NotebookLMSessionExpired,
    NotebookLMTimeout,
    NotebookLMUnknownResponse,
)


# ----------------------------------------------------------------------
# Runner 抽象:让单元测试可以替换 subprocess.run
# ----------------------------------------------------------------------

@dataclass
class CommandResult:
    """子进程执行结果(便于 fake)。"""

    returncode: int
    stdout: str
    stderr: str


Runner = Callable[[Sequence[str], dict, int], CommandResult]
"""Runner 协议: ``(argv, env, timeout_seconds) -> CommandResult``。"""


def default_runner(argv: Sequence[str], env: dict, timeout: int) -> CommandResult:
    """生产环境默认 runner(基于 ``subprocess.run``)。"""
    try:
        completed = subprocess.run(
            list(argv),
            env={**os.environ, **env},
            capture_output=True,
            text=True,
            # CLI (Node) emits UTF-8; without this, Windows decodes stdout/stderr
            # as the locale code page (GBK/CP936), which crashes the subprocess
            # reader thread on non-ASCII answers and silently loses the output.
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        # 没装 npx / node
        raise NotebookLMNotInstalled(f"executable not found: {argv[0]!r}") from exc
    except subprocess.TimeoutExpired as exc:
        raise NotebookLMTimeout(f"timeout after {timeout}s: {' '.join(map(str, argv))}") from exc
    return CommandResult(
        returncode=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
    )


# ----------------------------------------------------------------------
# Config dataclass
# ----------------------------------------------------------------------

# 0.2.0 中各子命令实际接受的 transport-style flags(从 ``--help`` 实测得到)。
# 注意 ``diagnose`` 不接受任何 flag,从而单独处理。
_SUBCMD_FLAGS: dict[str, set[str]] = {
    "list": {"transport", "session_path", "profile", "headless", "chrome_path"},
    "detail": {"transport", "session_path", "profile", "headless", "chrome_path"},
    "chat": {"transport", "session_path", "profile", "headless", "chrome_path"},
    "audio": {"transport", "session_path", "profile", "headless", "chrome_path"},
    "analyze": {"transport", "session_path", "profile", "headless", "chrome_path"},
    "diagnose": set(),
    "export-session": {"transport", "session_path", "profile", "headless", "chrome_path"},
    "import-session": set(),
}


@dataclass
class NotebookLMClientConfig:
    """``configs/notebooklm.yaml::cli`` 的精简映射。"""

    command: list[str] = field(default_factory=lambda: ["npx", "notebooklm-client"])
    transport: str = "auto"
    home_dir: str | None = "~/.notebooklm"
    session_path: str | None = None
    proxy: str | None = None
    profile_dir: str | None = None
    chrome_path: str | None = None
    headless: bool = True
    timeout_seconds: int = 180
    extra_env: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "NotebookLMClientConfig":
        data = data or {}
        return cls(
            command=list(data.get("command") or ["npx", "notebooklm-client"]),
            transport=data.get("transport", "auto"),
            home_dir=data.get("home_dir") or "~/.notebooklm",
            session_path=data.get("session_path"),
            proxy=data.get("proxy"),
            profile_dir=data.get("profile_dir"),
            chrome_path=data.get("chrome_path"),
            headless=bool(data.get("headless", True)),
            timeout_seconds=int(data.get("timeout_seconds", 180)),
            extra_env=dict(data.get("extra_env") or {}),
        )


# ----------------------------------------------------------------------
# Client
# ----------------------------------------------------------------------

class NotebookLMClient:
    """``notebooklm-client@0.2.0`` 的 Python 包装。"""

    _UNSUPPORTED_INGEST = (
        "notebooklm-client 0.2.0 没有 'notebook create' / 'source add' / 'source delete' 子命令。"
        "请在 NotebookLM 网页端预先建好 notebook 与 source,再通过 "
        "configs/notebooklm.yaml::notebook_strategy.shared_notebook_id 把现成 ID 提供给本系统。"
    )

    def __init__(
        self,
        config: NotebookLMClientConfig | dict[str, Any] | None = None,
        *,
        runner: Runner | None = None,
    ) -> None:
        if isinstance(config, dict) or config is None:
            config = NotebookLMClientConfig.from_dict(config or {})
        self.config = config
        self._runner = runner or default_runner

    # ------------------------------------------------------------------
    # 高层封装
    # ------------------------------------------------------------------
    def list_notebooks(self) -> list[dict]:
        """列出当前账号下所有 notebook。"""
        data = self._run("list", positional=[], extra=[])
        if isinstance(data, dict) and "notebooks" in data:
            return list(data["notebooks"])
        if isinstance(data, list):
            return data
        # 0.2.0 也可能直接给 raw 文本(非 JSON);上层只用作健康检查,允许兜底为空
        raise NotebookLMUnknownResponse(f"unexpected list response: {data!r}")

    def create_notebook(self, name: str) -> dict:
        """0.2.0 不支持 —— 抛 NotImplementedError 而不是悄悄报错。"""
        raise NotImplementedError(self._UNSUPPORTED_INGEST)

    def add_file_source(self, notebook_id: str, file_path: Path) -> dict:
        raise NotImplementedError(self._UNSUPPORTED_INGEST)

    def add_url_source(self, notebook_id: str, url: str) -> dict:
        raise NotImplementedError(self._UNSUPPORTED_INGEST)

    def add_text_source(self, notebook_id: str, title: str, text: str) -> dict:
        raise NotImplementedError(self._UNSUPPORTED_INGEST)

    def get_source_summary(self, source_id: str) -> str:
        """0.2.0 没有 source-summary 命令,占位返回空串。"""
        return ""

    def send_chat(self, notebook_id: str, query: str, source_ids: list[str]) -> dict:
        """与 notebook 对话。

        - ``source_ids`` 为空时省略 ``--source-ids`` flag,CLI 默认 "all"(查全部 source);
        - 非空时拼成单个逗号分隔字符串(0.2.0 协议)。

        预期响应字段尽力解析:``text`` / ``answer`` / ``threadId`` 等。CLI 输出非
        JSON 时本方法仍会返回 ``{"raw": "..."}``,由上层 ``answer_parser`` 处理。
        """
        positional = [str(notebook_id)]
        extra = ["--question", query]
        if source_ids:
            extra += ["--source-ids", ",".join(map(str, source_ids))]
        result = self._run("chat", positional=positional, extra=extra)
        # 0.2.0 browser transport 直接给纯文本(markdown)而非 JSON;_run 已把这种情况
        # 包成 ``{"raw": "..."}``。归一成 ``{"text": "..."}`` 让上层 backend 一致读 text。
        if isinstance(result, dict):
            if "text" not in result and "answer" not in result and result.get("raw"):
                return {"text": str(result["raw"]), **{k: v for k, v in result.items() if k != "raw"}}
            return result
        if isinstance(result, str) and result:
            return {"text": result}
        raise NotebookLMUnknownResponse(f"chat response not a dict: {result!r}")

    def delete_source(self, source_id: str) -> bool:
        """0.2.0 不支持。"""
        raise NotImplementedError(self._UNSUPPORTED_INGEST)

    def diagnose(self) -> dict:
        """``npx notebooklm-client diagnose`` 的诊断报告,用于 health()。

        0.2.0 中 ``diagnose`` 不接受任何 flag,所以走专门分支。
        """
        try:
            return self._run("diagnose", positional=[], extra=[], allow_subcmd_flags=False)
        except NotebookLMError as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # 底层
    # ------------------------------------------------------------------
    def _run(
        self,
        subcmd: str,
        *,
        positional: Sequence[str],
        extra: Sequence[str],
        allow_subcmd_flags: bool = True,
    ) -> Any:
        """构造并执行 ``argv``。

        注意 0.2.0 里 ``--home`` 是全局 option(必须放在 subcommand **之前**)。
        其它 flag 则按 ``_SUBCMD_FLAGS`` 白名单挑选,避免传给不接受的子命令。
        """
        argv: list[str] = list(self.config.command)
        # 全局 option:仅 --home 在 0.2.0 是真正全局的
        if self.config.home_dir:
            argv += ["--home", os.path.expanduser(self.config.home_dir)]
        argv.append(subcmd)
        argv.extend(positional)
        if allow_subcmd_flags:
            argv.extend(self._subcmd_flags(subcmd))
        argv.extend(extra)
        env = self._build_env()
        result = self._runner(argv, env, self.config.timeout_seconds)

        if result.returncode != 0:
            self._raise_from_stderr(result.stderr, argv)

        stdout = result.stdout.strip()
        if not stdout:
            return {}
        # 0.2.0 没 --json,但许多子命令本身就出 JSON;尽量解析
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            line = self._extract_last_json_line(stdout)
            if line is not None:
                return line
            return {"raw": stdout}

    def _subcmd_flags(self, subcmd: str) -> list[str]:
        """按 ``_SUBCMD_FLAGS`` 白名单为 ``subcmd`` 拼装合法 flag。"""
        allowed = _SUBCMD_FLAGS.get(subcmd, set())
        args: list[str] = []
        if "transport" in allowed and self.config.transport:
            args += ["--transport", self.config.transport]
        if "session_path" in allowed and self.config.session_path:
            args += ["--session-path", os.path.expanduser(self.config.session_path)]
        if "profile" in allowed and self.config.profile_dir:
            args += ["--profile", os.path.expanduser(self.config.profile_dir)]
        if "chrome_path" in allowed and self.config.chrome_path:
            args += ["--chrome-path", self.config.chrome_path]
        if "headless" in allowed and self.config.headless:
            args += ["--headless"]
        return args

    def _build_env(self) -> dict[str, str]:
        env: dict[str, str] = {}
        if self.config.proxy:
            env["HTTPS_PROXY"] = self.config.proxy
        if self.config.home_dir:
            env["NOTEBOOKLM_HOME"] = os.path.expanduser(self.config.home_dir)
        env.update(self.config.extra_env)
        return env

    @staticmethod
    def _extract_last_json_line(stdout: str):
        # 倒序扫描,找第一行能 json.loads 成功的
        for line in reversed(stdout.splitlines()):
            line = line.strip()
            if not line.startswith("{") and not line.startswith("["):
                continue
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
        return None

    @staticmethod
    def _raise_from_stderr(stderr: str, argv: Sequence[str]) -> None:
        message = stderr.strip() or "unknown error"
        msg_lower = message.lower()
        cmd_str = shlex.join(map(str, argv))
        if "session" in msg_lower and ("expired" in msg_lower or "invalid" in msg_lower or "no session" in msg_lower):
            raise NotebookLMSessionExpired(f"{message}\ncmd: {cmd_str}")
        if "rate" in msg_lower and "limit" in msg_lower:
            raise NotebookLMRateLimited(f"{message}\ncmd: {cmd_str}")
        if "command not found" in msg_lower or "not installed" in msg_lower:
            raise NotebookLMNotInstalled(f"{message}\ncmd: {cmd_str}")
        if "timeout" in msg_lower:
            raise NotebookLMTimeout(f"{message}\ncmd: {cmd_str}")
        raise NotebookLMError(f"{message}\ncmd: {cmd_str}")
