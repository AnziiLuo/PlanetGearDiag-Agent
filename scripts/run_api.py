"""启动 FastAPI 服务的便捷脚本（阶段 1）。

阶段 1 的开发环境通常用 SQLite + 本地 object store，所以这个脚本只是把 uvicorn
的常用参数固定下来，避免每次手敲。生产部署请用 systemd / docker / supervisor。

用法::

    python scripts/run_api.py             # 等价于 uvicorn app.main:app --reload
    python scripts/run_api.py --port 9000 # 临时换端口
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Support direct execution from a source checkout.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Claude/Codex 的具体启动环境在 main() 解析 backend 后设置，避免 Codex 模式
# 被 Claude 网关的代理清理逻辑影响。

# ============================================================================
# Native Codex CLI provider defaults.
#
# CodexProvider 直接运行 ``codex exec - --json --ephemeral``，不经过 acpx /
# codex-acp。prompt 走 stdin，默认 read-only sandbox，并忽略 repo rules，避免把
# Codex 变成第二个自由执行 agent；业务工具仍由 controller 调度。
# ============================================================================
os.environ.setdefault("CODEX_CWD", str(ROOT))
os.environ.setdefault("CODEX_SANDBOX", "read-only")
os.environ.setdefault("CODEX_EPHEMERAL", "1")
os.environ.setdefault("CODEX_IGNORE_RULES", "1")


def _apply_llm_backend(backend: str) -> None:
    """把启动 backend 映射为默认任务 provider，不再经过 acpx/codex-acp。

    anthropic 仅保留为标准 Messages API 的简单扩展点；日常 Claude 通道使用
    claude --print，不再复用 Claude Code 配置或网关兼容逻辑。
    """
    backend = (backend or "mock").strip().lower()
    if backend not in {"mock", "claude", "codex", "anthropic", "deepseek"}:
        backend = "mock"
    provider = backend
    os.environ["LLM_BACKEND"] = backend
    os.environ["AGENTIC_DEFAULT_PROVIDER"] = provider

    # 旧环境变量仅为兼容已有启动脚本；provider 工厂不再据此选择 acpx 路径。
    os.environ["ACPX_BACKEND"] = backend
    os.environ["ACPX_USE_CLAUDE_PRINT"] = "1" if backend == "claude" else "0"

    if backend == "claude":
        os.environ.setdefault("CLAUDE_PRINT_CWD", str(ROOT))
        os.environ.setdefault("CLAUDE_PRINT_ALLOWED_TOOLS", "")
        if os.environ.get("ANTHROPIC_AUTH_TOKEN") and not os.environ.get("ANTHROPIC_API_KEY"):
            os.environ["ANTHROPIC_API_KEY"] = os.environ["ANTHROPIC_AUTH_TOKEN"]
        for proxy_env in (
            "HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"
        ):
            os.environ.pop(proxy_env, None)


def _apply_reasoning_detail(detail: str) -> None:
    """Set the public diagnostic-rationale verbosity inherited by reload workers."""
    normalized = (detail or "concise").strip().lower()
    if normalized not in {"concise", "detailed"}:
        normalized = "concise"
    os.environ["AGENTIC_REASONING_DETAIL"] = normalized


def _load_project_env() -> None:
    """Load local credentials while preserving explicitly exported variables."""
    load_dotenv(ROOT / ".env", override=False)


def main() -> None:
    _load_project_env()
    parser = argparse.ArgumentParser(description="Run PlanetGearDiag-Agent FastAPI server")
    parser.add_argument("--host", default="127.0.0.1", help="bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="bind port (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="enable hot reload (dev only)")
    parser.add_argument(
        "--llm-backend",
        "--acpx-backend",
        dest="llm_backend",
        choices=["mock", "claude", "codex", "anthropic", "deepseek"],
        default=os.getenv("LLM_BACKEND", os.getenv("ACPX_BACKEND", "mock")),
        help="默认 LLM 后端: mock=离线连通性检查; codex=原生 codex exec; claude=claude --print; anthropic=标准 Messages API; deepseek=DeepSeek HTTP API。--acpx-backend 为兼容别名。",
    )
    parser.add_argument(
        "--reasoning-detail",
        choices=["concise", "detailed"],
        default=os.getenv("AGENTIC_REASONING_DETAIL", "concise"),
        help=(
            "公开诊断分析详细度: concise=默认简要决策依据; "
            "detailed=观察/证据/候选解释/权衡/动作理由的完整可审计摘要。"
        ),
    )
    args = parser.parse_args()

    # 必须在 uvicorn.run 之前设置，--reload 子进程才能继承默认 provider。
    _apply_llm_backend(args.llm_backend)
    _apply_reasoning_detail(args.reasoning_detail)

    # 延迟导入，避免 argparse --help 时也加载 uvicorn
    import uvicorn  # type: ignore[import-not-found]

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
