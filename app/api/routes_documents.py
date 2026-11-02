"""阶段 4：文档库路由（``/documents``）。

立场：
- 阶段 4 文献库的 CRUD；
- 上传 PDF → 提取片段 → 入库；
- 阶段 4 RAG retrieval 的数据源。

阶段 5 PR 5.1：upload / ingest_text / delete 三个写入端点通过
``@audit`` 装饰器写 ``audit_logs``。
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app._audit_decorator import audit
from app.dependencies import db_dep
from rag.backends.base import RAGBackendError
from rag.factory import RAGFactory

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload")
@audit("document_uploaded")
async def upload_document(
    file: UploadFile = File(...),
    metadata: str = Form("{}"),
    db: Session = Depends(db_dep),
) -> dict:
    try:
        raw_metadata = json.loads(metadata) if metadata else {}
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="metadata must be a JSON object") from exc

    factory = RAGFactory(db)
    raw = await file.read()
    suffix = Path(file.filename or "document").suffix or ".txt"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(raw)
        tmp_path = Path(tmp.name)
    try:
        result = factory.ingest_pipeline.run(tmp_path, raw_metadata=raw_metadata)
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except RAGBackendError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass

    return {
        "document": result.document.model_dump(mode="json"),
        "backend": result.backend_name,
        "n_chunks": len(result.chunks),
        "n_cards": len(result.cards),
        "warnings": result.warnings,
        "extra": result.extra,
    }


@router.post("/ingest_text")
@audit("document_ingested_text")
def ingest_text(
    payload: dict,
    db: Session = Depends(db_dep),
) -> dict:
    text = payload.get("text") or ""
    if not text.strip():
        raise HTTPException(status_code=400, detail="text is required")
    metadata = payload.get("metadata") or {}
    document_type = payload.get("document_type") or "unknown"
    filename = payload.get("filename") or "inline_document.md"

    factory = RAGFactory(db)
    try:
        result = factory.ingest_pipeline.run_text(
            filename=filename,
            text=text,
            raw_metadata=metadata,
            document_type=document_type,
        )
    except RAGBackendError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "document": result.document.model_dump(mode="json"),
        "backend": result.backend_name,
        "n_chunks": len(result.chunks),
        "n_cards": len(result.cards),
        "warnings": result.warnings,
        "extra": result.extra,
    }


@router.get("")
def list_documents(db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    return {"documents": [d.model_dump(mode="json") for d in factory.document_repo.list_all()]}


@router.get("/{document_id}")
def get_document(document_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    doc = factory.document_repo.get(document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="document not found")
    chunks = factory.chunk_repo.list_by_document(document_id)
    return {
        "document": doc.model_dump(mode="json"),
        "chunks": [c.model_dump(mode="json") for c in chunks],
    }


@router.delete("/{document_id}")
@audit("document_deleted")
def delete_document(document_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    try:
        deleted = factory.backend.delete_document(document_id)
    except RAGBackendError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="document not found")
    return {"deleted": True, "document_id": document_id, "backend": factory.backend_name}
