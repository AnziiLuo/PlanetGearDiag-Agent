"""阶段 1：工件路由（``/artifacts``）。

立场：
- 大数组通过 artifact 落盘（PNG / NPZ）；本路由提供下载与缩略图；
- ``GET /artifacts/{id}/download`` 直接返回二进制流；
- ``GET /artifacts/{id}/preview`` 返回 PNG（NPZ → 转 PNG）。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from core.config import get_settings
from db.repositories.artifact_repository import ArtifactRepository

router = APIRouter(prefix="/api/artifacts", tags=["artifacts"])


def _resolve_local_uri(uri: str) -> Path:
    """``local://rel/path`` → 绝对路径. 防越权 (rel_path 含 ../.. 逃出 artifact_root).

    新前端 (前端设计修改计划.md §4.2) 直接 ``<img src="/api/artifacts/{id}/content">``
    引用图. 之前没做路径越权防御 — 加 ``is_relative_to`` 校验, 防 ``../../../etc/passwd``.
    """
    if not uri.startswith("local://"):
        raise HTTPException(status_code=400, detail="unsupported artifact uri")
    rel_path = uri.removeprefix("local://")
    root = Path(get_settings().artifact_root).resolve()
    resolved = (root / rel_path).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        # rel_path 含 ../.. 逃出 root, 拒绝
        raise HTTPException(status_code=400, detail="invalid artifact path") from exc
    return resolved


@router.get("/{artifact_id}")
def get_artifact(artifact_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    item = ArtifactRepository(db).get(artifact_id)
    if item is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    return item.model_dump(mode="json")


@router.get("/session/{session_id}")
def list_session_artifacts(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    items = ArtifactRepository(db).list_by_session(session_id)
    return {"artifacts": [item.model_dump(mode="json") for item in items]}


@router.get("/{artifact_id}/content")
def get_artifact_content(artifact_id: str, db: Session = Depends(db_dep)) -> FileResponse:
    item = ArtifactRepository(db).get(artifact_id)
    if item is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    path = _resolve_local_uri(item.uri)
    if not path.exists():
        raise HTTPException(status_code=404, detail="artifact file not found")
    return FileResponse(path)
