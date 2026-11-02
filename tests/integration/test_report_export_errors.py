from datetime import datetime, timezone
import re

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.api.routes_report_export import router
from app.dependencies import db_dep
from db.repositories.report_repository import ReportRepository
from db.repositories.report_export_repository import ReportExportRepository
from db.repositories.report_validation_repository import ReportValidationRepository
from schemas.report_schema import ReportRecord
from schemas.report_validation_schema import ReportValidationIssue, ReportValidationResult


@pytest.fixture
def client(db_session):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[db_dep] = lambda: db_session
    with TestClient(app) as client:
        yield client


def seed_report(db, language, *, failed_status=False, validation=True):
    now = datetime.now(timezone.utc)
    report = ReportRepository(db).create(ReportRecord(
        report_id="REPORT_export_error", session_id="DS_export_error",
        report_type="default_diagnosis_report", template_name="default_diagnosis_report",
        title="Diagnostic report", language=language,
        status="validation_failed" if failed_status else "draft", created_at=now,
    ))
    if validation:
        ReportValidationRepository(db).create(ReportValidationResult(
            validation_result_id="RV_export_error", report_id=report.report_id,
            status="failed", issue_count=1, high_issue_count=1, created_at=now,
            issues=[ReportValidationIssue(issue_id="RVI_export_error", rule_name="unsupported_claim",
                                          severity="high", message="Unsupported claim.")],
        ))
    return report


def test_missing_report_returns_404(client):
    response = client.post("/api/report-exports/REPORT_missing/export",
                           json={"report_id": "REPORT_missing", "format": "html"})
    assert response.status_code == 404
    assert "REPORT_missing" in response.json()["detail"]


@pytest.mark.parametrize("language", ["zh", "en"])
@pytest.mark.parametrize("failed_status,validation", [(True, False), (False, True), (True, True)])
def test_validation_conflict_is_localized_without_export(client, db_session, language, failed_status, validation):
    report = seed_report(db_session, language, failed_status=failed_status, validation=validation)
    response = client.post(f"/api/report-exports/{report.report_id}/export",
                           json={"report_id": report.report_id, "format": "html"})
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert report.report_id in detail
    assert ("unsupported_claim" if validation else "validation_failed") in detail
    if validation:
        assert "RV_export_error" in detail
    if language == "en":
        assert "Export blocked" in detail
        assert not re.search(r"[\u4e00-\u9fff]", detail)
    else:
        assert "导出已阻止" in detail
    assert ReportExportRepository(db_session).list_by_report(report.report_id) == []
    assert ReportRepository(db_session).get(report.report_id).status == report.status


def test_explicit_force_keeps_existing_service_behavior(client, db_session):
    report = seed_report(db_session, "en", failed_status=True)
    response = client.post(f"/api/report-exports/{report.report_id}/export",
                           json={"report_id": report.report_id, "format": "json", "force": True})
    assert response.status_code == 200
    assert any(w.startswith("exported_with_failures") for w in response.json()["warnings"])


def test_valid_report_still_exports(client, db_session):
    report = seed_report(db_session, "en", validation=False)
    response = client.post(f"/api/report-exports/{report.report_id}/export",
                           json={"report_id": report.report_id, "format": "json"})
    assert response.status_code == 200


def test_unrelated_value_error_is_not_hidden(client, db_session, monkeypatch):
    report = seed_report(db_session, "en", validation=False)
    def broken(*args):
        raise ValueError("unrelated renderer failure")
    monkeypatch.setattr("report.report_export_service.ReportExportService.export", broken)
    with pytest.raises(ValueError, match="unrelated renderer failure"):
        client.post(f"/api/report-exports/{report.report_id}/export",
                    json={"report_id": report.report_id, "format": "html"})
