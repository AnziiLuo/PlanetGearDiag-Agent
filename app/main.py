"""FastAPI entry point for the diagnostic workbench and CLI workflows."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI

from app.api import (
    routes_health,
    routes_assets,
    routes_upload,
    routes_signals,
    routes_sessions,
    routes_artifacts,
    routes_hypotheses,
    routes_evidence,
    routes_spectra,
    routes_context,
    routes_agentic_runs,
    routes_reports,
    routes_report_export,
    routes_documents,
    routes_knowledge_cards,
    routes_rag,
    routes_retrieval,
    routes_citations,
    routes_claim_verification,
    routes_notebooklm,
)
from app.middleware import register_middleware
from core.config import get_settings
from core.logging import configure_logging
from db.database import Base, engine
from db.schema_compat import ensure_report_language_column
import db.models  # noqa: F401

_logger = logging.getLogger(__name__)
configure_logging()
settings = get_settings()


def _bootstrap_schema() -> None:
    """Create current tables and preserve the language of older local runs."""
    Base.metadata.create_all(bind=engine)
    ensure_report_language_column(engine)


_bootstrap_schema()
app = FastAPI(title=settings.app_name)
register_middleware(app)


@app.on_event("startup")
async def _register_sse_loop() -> None:
    """Let background controller threads publish events to SSE subscribers."""
    import asyncio

    from agents.agentic_runtime import register_loop

    register_loop(asyncio.get_running_loop())


for router in (
    routes_health.router,
    routes_assets.router,
    routes_upload.router,
    routes_signals.router,
    routes_sessions.router,
    routes_artifacts.router,
    routes_hypotheses.router,
    routes_evidence.router,
    routes_spectra.router,
    routes_context.router,
    routes_agentic_runs.router,
    routes_reports.router,
    routes_report_export.router,
    routes_documents.router,
    routes_knowledge_cards.router,
    routes_rag.router,
    routes_retrieval.router,
    routes_citations.router,
    routes_claim_verification.router,
    routes_notebooklm.router,
):
    app.include_router(router)

# Serve a built workbench on the API port when available in the checkout.
_FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_FRONTEND_DIST, html=True), name="frontend")
    _logger.info("frontend mounted at / (dist=%s)", _FRONTEND_DIST)
