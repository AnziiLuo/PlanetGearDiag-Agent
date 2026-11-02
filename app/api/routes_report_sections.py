"""阶段 7：报告小节路由（``/reports/{id}/sections``）。

立场：报告由若干 section 组成（背景、证据、结论、建议）；
本路由支持单 section 的 GET / PATCH / 顺序调整。"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.report_audit_repository import ReportAuditRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.report_section_repository import ReportSectionRepository


router = APIRouter(prefix="/api/report-sections", tags=["report-sections"])


class SectionPatchPayload(BaseModel):
    content_markdown: str | None = None
    title: str | None = None
    status: str | None = None
    editor: str | None = None
    edit_reason: str | None = None
    linked_claim_ids: list[str] = Field(default_factory=list)


@router.get("/{section_id}")
def get_section(section_id: str, db: Session = Depends(db_dep)) -> dict:
    section = ReportSectionRepository(db).get(section_id)
    if section is None:
        raise HTTPException(status_code=404, detail="section not found")
    return section.model_dump(mode="json")


@router.patch("/{section_id}")
def patch_section(
    section_id: str,
    payload: SectionPatchPayload,
    db: Session = Depends(db_dep),
) -> dict:
    repo = ReportSectionRepository(db)
    section = repo.get(section_id)
    if section is None:
        raise HTTPException(status_code=404, detail="section not found")

    if payload.content_markdown is not None:
        section.content_markdown = payload.content_markdown
    if payload.title is not None:
        section.title = payload.title
    if payload.status is not None:
        section.status = payload.status  # type: ignore[assignment]
    if payload.linked_claim_ids:
        section.linked_claim_ids = payload.linked_claim_ids
    section.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

    saved = repo.update(section)

    # Manual section edits invalidate review and validation until the report is checked again.
    report_repo = ReportRepository(db)
    report = report_repo.get(saved.report_id)
    if report is not None:
        report.status = "draft"
        report.validation_result_id = None
        report.review_id = None
        report.updated_at = section.updated_at
        report_repo.update(report)

    ReportAuditRepository(db).log_event(
        event_type="section_edited",
        actor=payload.editor,
        report_id=saved.report_id,
        payload={
            "section_id": saved.section_id,
            "edit_reason": payload.edit_reason,
        },
    )
    return saved.model_dump(mode="json")
