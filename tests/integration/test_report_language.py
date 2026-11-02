from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import re
from string import Formatter
from threading import Barrier

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from agents.agentic_controller import AgenticController
from agents.agentic_runtime import AgenticRuntime, _run_in_thread_inner
from agents.report_agent import ReportAgent
from app.api.routes_assets import create_asset
from app.dependencies import get_object_store, get_skill_registry
from db.repositories.agent_run_repository import AgentRunRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.session_repository import SessionRepository
from db.schema_compat import ensure_report_language_column
from reasoning.hypothesis_initializer import build_initial_states
from report.figure_inliner import FigureInliner
from report.localization import report_locale, tr
from report.narrative_rewriter import NarrativeRewriter, SYSTEM_PROMPT_EN
from report.report_claim_builder import ReportClaimBuilder
from report.report_export_service import ReportExportService
from report.report_outline_builder import ReportOutlineBuilder
from report.report_section_builder import ReportSectionBuilder
from schemas.agentic_schema import AgenticRunCreateRequest
from schemas.asset_schema import AssetCreateRequest
from schemas.llm_schema import LLMGenerateResponse
from schemas.report_export_schema import ReportExportRequest
from schemas.report_schema import ReportCreateRequest


def seed_session(db, payload):
    asset = create_asset(AssetCreateRequest(**deepcopy(payload)), db=db)
    session = SessionRepository(db).create(
        session_id="DS_language", asset_id=asset.asset_id, signal_ids=[],
        user_goal="Inspect gearbox vibration", blackboard_initialized=False,
    )
    for state in build_initial_states(session.session_id):
        state.current_score = 0.42 if state.name == "planet_gear_local_fault" else 0.10
        HypothesisRepository(db).upsert(state)
    return session


def test_run_language_survives_repository_and_worker(db_session, sample_asset_payload, monkeypatch):
    session = seed_session(db_session, sample_asset_payload)
    runtime = AgenticRuntime(db_session, get_skill_registry(), get_object_store())
    run = runtime.create_run(AgenticRunCreateRequest(session_id=session.session_id, report_language="en"))
    assert AgentRunRepository(db_session).get(run.agent_run_id).report_language == "en"
    received = {}

    class Controller:
        def __init__(self, **kwargs):
            received.update(kwargs)

        def run(self):
            return {"steps_used": 0, "finalized": None}

    monkeypatch.setattr("agents.agentic_runtime.AgenticController", Controller)
    _run_in_thread_inner(run.agent_run_id, get_skill_registry(), get_object_store())
    assert received["report_language"] == "en"
    assert AgentRunRepository(db_session).get(run.agent_run_id).report_language == "en"
    assert AgenticRunCreateRequest(session_id=session.session_id).report_language == "zh"
    with pytest.raises(ValidationError):
        AgenticRunCreateRequest(session_id=session.session_id, report_language="fr")


def test_language_http_contract(db_session, sample_asset_payload):
    from app.main import app

    session = seed_session(db_session, sample_asset_payload)
    with TestClient(app) as client:
        created = client.post("/api/agentic-runs", json={"session_id": session.session_id, "report_language": "en"})
        assert created.status_code == 200
        run = created.json()
        assert run["report_language"] == "en"
        assert client.get(f"/api/agentic-runs/{run['agent_run_id']}").json()["report_language"] == "en"
        rejected = client.post("/api/agentic-runs", json={"session_id": session.session_id, "report_language": "fr"})
        assert rejected.status_code == 422


def test_legacy_database_language_upgrade_preserves_runs(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE agent_runs (agent_run_id VARCHAR(64) PRIMARY KEY, goal TEXT)"))
            connection.execute(text("INSERT INTO agent_runs VALUES ('old-run', 'existing goal')"))
        ensure_report_language_column(engine)
        ensure_report_language_column(engine)
        with engine.connect() as connection:
            assert connection.execute(text("SELECT goal, report_language FROM agent_runs")).one() == ("existing goal", "zh")
        assert "report_language" in {column["name"] for column in inspect(engine).get_columns("agent_runs")}
    finally:
        engine.dispose()


def test_two_report_languages_preserve_diagnosis_and_existing_html(db_session, sample_asset_payload, tmp_path):
    session = seed_session(db_session, sample_asset_payload)
    hypotheses = HypothesisRepository(db_session).list_by_session(session.session_id)
    scores_before = [(h.name, h.current_score, h.confidence_level) for h in hypotheses]
    reports = {}
    for language in ("zh", "en"):
        result = ReportAgent(db_session).generate_draft(ReportCreateRequest(session_id=session.session_id, language=language))
        report, sections = result["report"], result["sections"]
        assert report.language == language
        reports[language] = report
        body = "\n".join(section.content_markdown for section in sections)
        if language == "en":
            assert "The candidate with the greatest current support" in body
            assert "planet_gear_local_fault" in body
            assert "0.42" in body
            # Original source fields may retain their language; this fixture is English.
            assert not re.search(r"[\u4e00-\u9fff]", body)
        else:
            assert "当前支持度最高" in body
        export = ReportExportService(db_session, artifact_root=tmp_path).export(
            ReportExportRequest(report_id=report.report_id, format="html", force=True)
        )
        destination = tmp_path / export.file_uri.removeprefix("local://")
        html = destination.read_text(encoding="utf-8")
        assert f'lang="{"en" if language == "en" else "zh-CN"}"' in html
        assert ("Diagnostic report" if language == "en" else "诊断报告") in html
        if language == "en":
            assert 'aria-label="Collapse/expand"' in html
        if language == "zh":
            original_path, original_bytes = destination, destination.read_bytes()
    assert original_path.read_bytes() == original_bytes
    assert ReportRepository(db_session).get(reports["zh"].report_id).language == "zh"
    assert scores_before == [(h.name, h.current_score, h.confidence_level) for h in HypothesisRepository(db_session).list_by_session(session.session_id)]


def test_all_report_templates_have_english_deterministic_fallback():
    formatter = Formatter()
    catalog = json.loads((Path(__file__).parents[2] / "report/locales/en.json").read_text(encoding="utf-8"))
    for source, target in catalog.items():
        fields = lambda value: sorted((name, spec, conversion) for _, name, spec, conversion in formatter.parse(value) if name is not None)
        assert fields(source) == fields(target), source
    builder = ReportOutlineBuilder()
    for template in builder.template_config["templates"]:
        for section in builder.build_outline("REPORT_en", template, language="en"):
            context = {"language": "en"}
            claims = ReportClaimBuilder().build_for_section("REPORT_en", section.section_id, section.section_type, context)
            ReportSectionBuilder().build_section(section, context, claims)
            assert not re.search(r"[\u4e00-\u9fff]", section.content_markdown), section.section_type


def test_narrative_uses_english_and_rejects_wrong_language():
    section = ReportOutlineBuilder().build_outline("REPORT_en", "default_diagnosis_report", "en")[0]
    section.content_markdown = "The current evidence is limited. Additional measurements and expert review are required."
    context = {"language": "en", "top_hypotheses": [{"name": "planet_gear_local_fault", "current_score": 0.42}]}
    claims = ReportClaimBuilder().build_for_section("REPORT_en", section.section_id, "conclusion", context)

    class WrongLanguage:
        def generate(self, request):
            assert request.messages[0].content == SYSTEM_PROMPT_EN
            assert "始终用简体中文" not in request.messages[0].content
            return LLMGenerateResponse(raw_text="这是一段不遵守所选语言的中文报告内容。" * 8)

    original = section.content_markdown
    assert NarrativeRewriter(WrongLanguage()).rewrite(section, context, claims).content_markdown == original
    prompt = NarrativeRewriter(None)._build_prompt(section, context, claims, original)
    assert prompt[0].content == SYSTEM_PROMPT_EN

    class EnglishProvider:
        def generate(self, request):
            return LLMGenerateResponse(raw_text="The candidate remains uncertain. Additional independent measurements are required before a fault can be confirmed.")

    assert NarrativeRewriter(EnglishProvider()).rewrite(section, context, claims).content_markdown.startswith("The candidate remains uncertain.")


def test_report_locale_is_isolated_between_concurrent_generations():
    barrier = Barrier(2)

    def render(language):
        with report_locale(language):
            barrier.wait(timeout=5)
            return tr("诊断报告")

    with ThreadPoolExecutor(max_workers=2) as executor:
        en = executor.submit(render, "en")
        zh = executor.submit(render, "zh")
        assert en.result() == "Diagnostic report"
        assert zh.result() == "诊断报告"
    assert tr("诊断报告") == "诊断报告"


def test_controller_cannot_override_users_saved_report_language(db_session, sample_asset_payload):
    session = seed_session(db_session, sample_asset_payload)
    runtime = AgenticRuntime(db_session, get_skill_registry(), get_object_store())
    run = runtime.create_run(AgenticRunCreateRequest(session_id=session.session_id, report_language="en"))
    controller = AgenticController(
        db=db_session, registry=get_skill_registry(), object_store=get_object_store(),
        agent_run_id=run.agent_run_id, session_id=session.session_id, user_goal="diagnose",
        provider_name="mock", report_language=run.report_language, persist_raw=False,
    )
    controller.llm = None  # exercise the complete deterministic report path offline
    result = controller._tool_generate_report({"language": "zh", "report_type": "short_summary_report"}, step_index=1)
    assert result["status"] != "report_error", result
    reports = ReportRepository(db_session).list_by_session(session.session_id)
    assert len(reports) == 1 and reports[0].language == "en"
    with report_locale("zh"):
        assert "Additional figures" in FigureInliner().render_orphan_appendix([{"uri": "local://plot.png"}], language="en")


def test_inline_figure_uses_report_locale_and_configured_storage():
    from core.config import get_settings

    root = Path(get_settings().artifact_root)
    (root / "plot.png").write_bytes(b"synthetic test artifact")
    section = ReportOutlineBuilder().build_outline("REPORT_plot", "default_diagnosis_report", "en")[0]
    section.content_markdown = "A spectral observation was recorded [EV_plot]."
    context = {
        "language": "en",
        "artifacts": [{"artifact_id": "ART_plot", "artifact_type": "PSD", "uri": "local://plot.png"}],
        "artifact_to_evidence_ids": {"ART_plot": ["EV_plot"]},
    }
    sections, orphans = FigureInliner().inline([section], context)
    assert not orphans
    assert "Figure: PSD (linked to EV_plot)" in sections[0].content_markdown
    assert "](../plot.png)" in sections[0].content_markdown
