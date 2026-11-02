"""FastAPI 应用入口。

阶段 1 的入口只挂 7 条路由（health / assets / upload / sessions / tools /
evidence / trace）。后续每个阶段都会向同一个 ``app`` 注册新的 router，注册顺序
理论上不影响行为，但保留为"按阶段分组追加"以便 review 时直观看到每阶段的入口。

阶段 6 PR 6.3：建表入口从 ``Base.metadata.create_all`` 切换到
``alembic upgrade head``。``alembic/`` 已补齐阶段 1 baseline + 阶段 6/8/9 缺失
迁移（``alembic模块分析与修改.md`` §2.4 + §6 P0），可作为生产路径。

为保留 dev / CI fallback：
- 默认（USE_ALEMBIC 未设或 false）继续走 ``Base.metadata.create_all``，因为
  CI 跑全量 pytest 时数百个 fixture 反复 ``drop_all + create_all``，alembic
  per-test 太慢；
- 生产部署 / 切 Postgres 时把 ``USE_ALEMBIC=true`` 写进 ``.env`` 让启动调
  ``alembic upgrade head``，与 Dockerfile / CI entrypoint 也统一用此命令。

新增 ``contract`` 测试 ``tests/contract/test_alembic_sync.py``：把 ``db.models``
的 ``Base.metadata`` 与 alembic head 比对，CI 强制守护，让阶段 6+ 漏掉迁移会
立刻被 CI 抓住（``alembic模块分析与修改.md`` §6 P1）。
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi import FastAPI

from app.api import (
    routes_agentic_runs,
    routes_analysis,
    routes_assets,
    routes_artifacts,
    routes_citations,
    routes_claim_verification,
    routes_context,
    routes_dashboard,
    routes_documents,
    routes_evidence,
    routes_evidence_graph,
    routes_health,
    routes_hypotheses,
    routes_knowledge_cards,
    routes_laui,
    routes_next_questions,
    routes_notebooklm,
    routes_peak_tables,
    routes_rag,
    routes_reference,
    routes_report_claims,
    routes_report_export,
    routes_report_sections,
    routes_reports,
    routes_retrieval,
    routes_segments,
    routes_sessions,
    routes_signals,
    routes_spectra,
    routes_tools,
    routes_upload,
)
from app.middleware import register_middleware
from core.config import get_settings
from core.logging import configure_logging
from db.database import Base, engine
import db.models  # noqa: F401

_logger = logging.getLogger(__name__)

configure_logging()
settings = get_settings()


def _bootstrap_schema() -> None:
    """阶段 6 PR 6.3：根据 ``USE_ALEMBIC`` env 决定建表方式。

    - ``USE_ALEMBIC=true``：调 ``alembic upgrade head``（生产 / 上 Postgres）；
    - 其他（默认）：保留 ``Base.metadata.create_all``（dev / CI 全量 pytest）。

    实现要点：
    - 失败 fallback 到 create_all 而不是抛异常 → 让 CI / dev 即便 alembic 出
      问题也能跑起来（生产部署应该单独跑 ``alembic upgrade head`` 一次性建表，
      启动时这里只是兜底）；
    - 显式把 ``DATABASE_URL`` 写进 alembic config 防止 ``alembic.ini`` 空 URL
      导致无 fallback。
    """
    use_alembic = os.environ.get("USE_ALEMBIC", "").lower() in ("1", "true", "yes")
    if use_alembic:
        try:
            ini_path = Path(__file__).resolve().parents[1] / "alembic.ini"
            cfg = AlembicConfig(str(ini_path))
            cfg.set_main_option("sqlalchemy.url", settings.database_url)
            command.upgrade(cfg, "head")
            _logger.info("alembic upgrade head completed")
            return
        except Exception as exc:  # noqa: BLE001 — startup 不能因 alembic 失败而崩
            _logger.warning(
                "alembic upgrade head failed (%s); fall back to create_all", exc
            )
    Base.metadata.create_all(bind=engine)
    from db.schema_compat import ensure_report_language_column

    ensure_report_language_column(engine)


_bootstrap_schema()

app = FastAPI(title=settings.app_name)
# 阶段 5 PR 5.1：启用 RequestIdMiddleware + CORSMiddleware。
register_middleware(app)


# ---- PoC ReAct controller: 注册 asyncio loop 让 controller thread 能 SSE 推送 ----
@app.on_event("startup")
async def _register_sse_loop() -> None:
    """让 agents.agentic_runtime 拿到主 event loop 引用, 给 cross-thread SSE pub/sub 用.

    agentic_controller._record_step 在 background thread 里跑, 写 message 后调
    publish_event → call_soon_threadsafe(主 loop, queue.put_nowait, payload),
    然后 SSE handler 在主 loop 内 ``async for evt in subscribe(run_id)`` yield.
    """
    import asyncio

    from agents.agentic_runtime import register_loop

    register_loop(asyncio.get_running_loop())

# ---- 核心路由（数据 + 会话 + skill + 证据） ----
app.include_router(routes_health.router)
app.include_router(routes_assets.router)
app.include_router(routes_upload.router)
app.include_router(routes_signals.router)
app.include_router(routes_sessions.router)
app.include_router(routes_tools.router)
app.include_router(routes_analysis.router)
app.include_router(routes_peak_tables.router)
app.include_router(routes_artifacts.router)
app.include_router(routes_hypotheses.router)
app.include_router(routes_evidence.router)
app.include_router(routes_spectra.router)
# ---- 理论参照 + 段管理 ----
app.include_router(routes_context.router)
app.include_router(routes_segments.router)
app.include_router(routes_reference.router)
# ---- 证据图 + 下一步问题 ----
app.include_router(routes_evidence_graph.router)
app.include_router(routes_next_questions.router)
# ---- PoC ReAct controller (/api/agentic-runs) ----
app.include_router(routes_agentic_runs.router)
# ---- RAG 知识增强 ----
app.include_router(routes_documents.router)
app.include_router(routes_knowledge_cards.router)
app.include_router(routes_rag.router)
app.include_router(routes_retrieval.router)
app.include_router(routes_citations.router)
app.include_router(routes_claim_verification.router)
app.include_router(routes_notebooklm.router)
# ---- 报告生成 ----
app.include_router(routes_reports.router)
app.include_router(routes_report_sections.router)
app.include_router(routes_report_claims.router)
app.include_router(routes_report_export.router)
app.include_router(routes_laui.router)
app.include_router(routes_dashboard.router)

# ---- 生产: mount 前端 SPA (frontend/dist) 到根路径 ----
# 前端设计修改计划.md §3.3: npm run build 产物由 FastAPI 同端口 serve, 避免另起 nginx.
# - 必须放在所有 router 注册之后, StaticFiles 默认会兜底所有未匹配路径
# - dist 不存在时跳过 (dev 模式用 Vite :5173 + /api proxy, 不需要 mount)
# - html=True 让 SPA 路由所有 GET 落到 index.html (前端 react 自己接管路由)
_FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_FRONTEND_DIST, html=True), name="frontend")
    _logger.info("frontend mounted at / (dist=%s)", _FRONTEND_DIST)
else:
    _logger.info(
        "frontend/dist not found, skipping SPA mount (dev mode uses vite :5173)"
    )
