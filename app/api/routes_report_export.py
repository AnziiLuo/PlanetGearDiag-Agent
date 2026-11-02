"""阶段 7：报告导出路由（``/reports/{id}/export``）。

立场：渲染 markdown → PDF / DOCX；阶段 8 评估对此路由进行端到端测试。

阶段 5 PR 5.1：``export`` POST 端点通过 ``@audit`` 装饰器写 ``audit_logs``。

新前端 (前端设计修改计划.md 方案 B): ``/{export_id}/content`` 返回导出文件二进制,
前端 iframe 直接嵌入 HTML 报告.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app._audit_decorator import audit
from app.dependencies import db_dep
from core.config import get_settings
from db.repositories.report_export_repository import ReportExportRepository
from report.report_export_service import ReportExportService
from schemas.report_export_schema import ReportExportRequest


router = APIRouter(prefix="/api/report-exports", tags=["report-exports"])


@router.post("/{report_id}/export")
@audit("report_exported", payload_keys=["report_id"])
def export_report(
    report_id: str, payload: ReportExportRequest, db: Session = Depends(db_dep)
) -> dict:
    if payload.report_id != report_id:
        raise HTTPException(status_code=400, detail="report_id mismatch")
    service = ReportExportService(db)
    report = service.report_repo.get(report_id)
    if report is None:
        # A missing report has no saved language to consult.
        raise HTTPException(status_code=404, detail=f"Report not found / 报告不存在: {report_id}")
    try:
        record = service.export(payload)
    except ValueError as exc:
        validation = service.validation_repo.get_latest_by_report(report_id)
        blocked = report.status == "validation_failed" or (
            validation is not None and validation.status == "failed"
        )
        if not blocked or payload.force:
            # Rendering/programming failures must not be disguised as a
            # validation conflict. The service remains the export authority.
            raise
        rules = ", ".join(sorted({issue.rule_name for issue in validation.issues})) if validation else ""
        rules = rules or "validation_failed"
        validation_id = validation.validation_result_id if validation else "—"
        if report.language == "en":
            detail = (
                f"Export blocked: report {report_id} has not passed validation "
                f"({validation_id}). Rules: {rules}. "
                "Review and resolve the validation issues before exporting. No export was created."
            )
        else:
            detail = (
                f"导出已阻止：报告 {report_id} 尚未通过验证（{validation_id}）。"
                f"规则：{rules}。请检查并解决验证问题后再导出，本次未生成导出文件。"
            )
        raise HTTPException(status_code=409, detail=detail) from exc
    return record.model_dump(mode="json")


@router.get("/{export_id}")
def get_export(export_id: str, db: Session = Depends(db_dep)) -> dict:
    record = ReportExportRepository(db).get(export_id)
    if record is None:
        raise HTTPException(status_code=404, detail="export not found")
    return record.model_dump(mode="json")


@router.get("/{report_id}/all")
def list_exports_for_report(report_id: str, db: Session = Depends(db_dep)) -> dict:
    records = ReportExportRepository(db).list_by_report(report_id)
    return {"exports": [r.model_dump(mode="json") for r in records]}


@router.get("/{export_id}/content")
def get_export_content(export_id: str, db: Session = Depends(db_dep)) -> FileResponse:
    """返回导出文件二进制 (HTML / PDF / DOCX / MD / JSON).

    前端 (方案 B) 用 ``<iframe src="...">`` 直接嵌 HTML 报告. file_uri 形如
    ``local://{session_id}/report_export/{report_id}_v{n}.{ext}``, base 是
    ``artifact_root``. 防越权: path 必须 resolve 在 artifact_root 内.
    """
    record = ReportExportRepository(db).get(export_id)
    if record is None:
        raise HTTPException(status_code=404, detail="export not found")
    if not record.file_uri.startswith("local://"):
        raise HTTPException(status_code=400, detail="unsupported export uri")
    rel = record.file_uri.removeprefix("local://")
    root = Path(get_settings().artifact_root).resolve()
    resolved = (root / rel).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid export path") from exc
    if not resolved.exists():
        raise HTTPException(status_code=404, detail="export file not found")
    return FileResponse(
        resolved,
        media_type=record.content_type or "application/octet-stream",
    )
