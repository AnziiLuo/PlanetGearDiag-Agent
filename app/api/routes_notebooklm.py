from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from rag.backends.notebooklm import NotebookLMRAGBackend, NotebookLMNotEnabled
from rag.factory import RAGFactory

router = APIRouter(prefix="/api/notebooklm", tags=["notebooklm"])


def _require_notebooklm(factory: RAGFactory) -> NotebookLMRAGBackend:
    backend = factory.backend
    if not isinstance(backend, NotebookLMRAGBackend):
        raise HTTPException(status_code=400, detail=f"NotebookLM backend not active: current backend is {factory.backend_name}")
    return backend


@router.get("/health")
def notebooklm_health(db: Session = Depends(db_dep)) -> dict:
    try:
        factory = RAGFactory(db)
    except NotebookLMNotEnabled as exc:
        return {
            "ok": False,
            "backend": "notebooklm",
            "details": {"configured": False},
            "warnings": [str(exc)],
        }
    backend = _require_notebooklm(factory)
    return backend.health()


@router.get("/notebooks")
def list_notebooks(db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    backend = _require_notebooklm(factory)
    return {
        "backend": factory.backend_name,
        "notebooks": [n.model_dump(mode="json") for n in backend.notebook_repo.list_all()],
    }


@router.get("/sources")
def list_sources(notebook_id: str | None = None, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    backend = _require_notebooklm(factory)
    if notebook_id:
        sources = backend.source_repo.list_by_notebook(notebook_id)
    else:
        sources = []
        for notebook in backend.notebook_repo.list_all():
            sources.extend(backend.source_repo.list_by_notebook(notebook.notebook_id))
    return {
        "backend": factory.backend_name,
        "sources": [s.model_dump(mode="json") for s in sources],
    }


@router.get("/chats")
def list_chats(session_id: str | None = None, notebook_id: str | None = None, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    backend = _require_notebooklm(factory)
    if session_id:
        chats = backend.chat_repo.list_by_session(session_id)
    elif notebook_id:
        chats = backend.chat_repo.list_by_notebook(notebook_id)
    else:
        chats = []
    return {
        "backend": factory.backend_name,
        "chats": [c.model_dump(mode="json") for c in chats],
    }
