"""PR 1.2 regression: ReportVersioning ``replacement is replacement`` always
evaluated to True, so the per-section status reset never reflected which
sections were actually edited. This test pins the corrected behaviour: an
edited section must drop to ``draft`` in the new version while untouched
sections keep their original status.
"""

from __future__ import annotations

from datetime import datetime, timezone

from db.repositories.report_claim_repository import ReportClaimRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.report_section_repository import ReportSectionRepository
from report.report_versioning import ReportVersioning
from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection
from core.ids import new_report_id, new_report_section_id


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _seed_report_with_sections(db_session) -> tuple[ReportRecord, ReportSection, ReportSection]:
    report = ReportRecord(
        report_id=new_report_id(),
        session_id="DS_test_versioning",
        agent_run_id=None,
        report_type="default_diagnosis_report",
        template_name="default_diagnosis_report",
        title="t",
        status="approved",
        language="zh",
        version=1,
        created_at=_now(),
    )
    ReportRepository(db_session).create(report)

    sec_keep = ReportSection(
        section_id=new_report_section_id(),
        report_id=report.report_id,
        section_type="executive_summary",
        title="executive_summary",
        order_index=0,
        content_markdown="original summary",
        status="approved",
        created_at=_now(),
    )
    sec_edit = ReportSection(
        section_id=new_report_section_id(),
        report_id=report.report_id,
        section_type="conclusion",
        title="conclusion",
        order_index=1,
        content_markdown="original conclusion",
        status="approved",
        created_at=_now(),
    )
    ReportSectionRepository(db_session).create(sec_keep)
    ReportSectionRepository(db_session).create(sec_edit)
    return report, sec_keep, sec_edit


def test_edited_section_resets_to_draft_untouched_keeps_status(db_session):
    report, sec_keep, sec_edit = _seed_report_with_sections(db_session)

    edited = sec_edit.model_copy(deep=True)
    edited.content_markdown = "revised conclusion"

    versioning = ReportVersioning(db_session)
    new_report = versioning.create_new_version(
        report_id=report.report_id,
        edited_sections=[edited],
        editor="expert_a",
        edit_reason="user revised conclusion",
    )

    new_sections = ReportSectionRepository(db_session).list_by_report(new_report.report_id)
    by_type = {s.section_type: s for s in new_sections}
    assert by_type["conclusion"].status == "draft"
    assert by_type["conclusion"].content_markdown == "revised conclusion"
    # Untouched section retains its original "approved" status.
    assert by_type["executive_summary"].status == "approved"
