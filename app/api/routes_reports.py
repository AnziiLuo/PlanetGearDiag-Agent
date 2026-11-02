"""诊断报告路由 (``/api/reports``)。

PoC ReAct controller 通过 ``_tool_generate_report`` 直接 import ReportAgent;
此处的 HTTP endpoint 主要给外部客户端 / LAUI 用. 移除了原 13 步独占的
``/validate`` / ``/review/request`` / ``/reviews`` endpoint (依赖
``ReportValidatorAgent`` / ``HumanReviewAgent`` 已删).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agents.report_agent import ReportAgent
from app._audit_decorator import audit
from app.dependencies import db_dep
from db.repositories.report_claim_repository import ReportClaimRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.report_section_repository import ReportSectionRepository
from report.report_versioning import ReportVersioning
from schemas.report_schema import ReportCreateRequest


router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.post("/generate")
@audit("report_generated")
def generate_report(payload: ReportCreateRequest, db: Session = Depends(db_dep)) -> dict:
    agent = ReportAgent(db)
    result = agent.generate_draft(payload)
    report = result["report"]
    return {
        "report_id": report.report_id,
        "status": report.status,
        "validation_result_id": report.validation_result_id,
        "section_ids": list(report.section_ids),
        "claim_ids": list(report.claim_ids),
        "title": report.title,
        "version": report.version,
    }


@router.get("/{report_id}")
def get_report(report_id: str, db: Session = Depends(db_dep)) -> dict:
    report = ReportRepository(db).get(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="report not found")
    return report.model_dump(mode="json")


@router.get("/session/{session_id}")
def list_reports_for_session(session_id: str, db: Session = Depends(db_dep)) -> dict:
    reports = ReportRepository(db).list_by_session(session_id)
    return {"reports": [r.model_dump(mode="json") for r in reports]}


@router.post("/{report_id}/finalize")
@audit("report_finalized", payload_keys=["report_id"])
def finalize_report(report_id: str, db: Session = Depends(db_dep)) -> dict:
    repo = ReportRepository(db)
    report = repo.get(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="report not found")
    if report.status not in ("approved", "exported"):
        raise HTTPException(
            status_code=409,
            detail=f"report status is {report.status}; cannot finalize",
        )
    from datetime import datetime, timezone

    report.status = "finalized"
    report.finalized_at = datetime.now(timezone.utc).replace(tzinfo=None)
    repo.update(report)
    return report.model_dump(mode="json")


@router.post("/{report_id}/new-version")
@audit("report_new_version", payload_keys=["report_id"])
def new_version(
    report_id: str,
    editor: str | None = None,
    edit_reason: str | None = None,
    db: Session = Depends(db_dep),
) -> dict:
    versioning = ReportVersioning(db)
    new_report = versioning.create_new_version(
        report_id=report_id, editor=editor, edit_reason=edit_reason
    )
    return new_report.model_dump(mode="json")


@router.delete("/{report_id}")
@audit("report_deleted", payload_keys=["report_id"])
def delete_report(report_id: str, db: Session = Depends(db_dep)) -> dict:
    deleted = ReportRepository(db).delete(report_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="report not found")
    return {"deleted": True, "report_id": report_id}


@router.get("/{report_id}/sections")
def list_sections(report_id: str, db: Session = Depends(db_dep)) -> dict:
    sections = ReportSectionRepository(db).list_by_report(report_id)
    return {"sections": [s.model_dump(mode="json") for s in sections]}


@router.get("/{report_id}/claims")
def list_claims(report_id: str, db: Session = Depends(db_dep)) -> dict:
    report = ReportRepository(db).get(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="report not found")
    claims = ReportClaimRepository(db).list_by_report(report_id)
    return {"claims": [c.model_dump(mode="json") for c in claims]}
