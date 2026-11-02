"""Exercise recorded explanations -> persisted report in both languages, offline."""
from __future__ import annotations

import json
import re

import pytest

from agents.agentic_controller import AgenticController
from agents.agentic_runtime import AgenticRuntime
from app.api.routes_assets import create_asset
from app.dependencies import get_object_store, get_skill_registry
from db.repositories.agent_message_repository import AgentMessageRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.report_section_repository import ReportSectionRepository
from db.repositories.session_repository import SessionRepository
from reasoning.hypothesis_initializer import build_initial_states
from schemas.agentic_schema import AgenticRunCreateRequest
from schemas.asset_schema import AssetCreateRequest
from schemas.evidence_schema import EvidenceObject
from schemas.llm_schema import LLMGenerateResponse


@pytest.mark.parametrize("language", ["zh", "en"])
def test_recorded_explanation_reaches_report_without_translation(
    db_session, sample_asset_payload, monkeypatch, language,
):
    asset = create_asset(AssetCreateRequest(**sample_asset_payload), db=db_session)
    session = SessionRepository(db_session).create(
        session_id="DS_bilingual_flow", asset_id=asset.asset_id, signal_ids=[],
        user_goal="检查齿轮箱；this input must not override the selected output language",
        blackboard_initialized=False,
    )
    evidence = EvidenceObject(
        evidence_id="EV_bilingual_123", session_id=session.session_id,
        evidence_type="spectral_peak", method="welch_psd", confidence_hint=0.5,
        observed={"frequency_hz": 123.456, "amplitude": 0.00789},
    )
    EvidenceRepository(db_session).create_many([evidence])
    for state in build_initial_states(session.session_id):
        state.current_score = 0.42 if state.name == "planet_gear_local_fault" else 0.1
        if state.name == "planet_gear_local_fault":
            state.supporting_evidence_ids = [evidence.evidence_id]
        HypothesisRepository(db_session).upsert(state)
    run = AgenticRuntime(db_session, get_skill_registry(), get_object_store()).create_run(
        AgenticRunCreateRequest(session_id=session.session_id, report_language=language)
    )
    explanation = (
        "The measured component at 123.456 Hz [EV_bilingual_123] needs independent confirmation."
        if language == "en" else
        "实测 123.456 Hz 分量 [EV_bilingual_123] 仍需独立证据确认。"
    )

    class ScriptedProvider:
        name = "codex"  # no per-step pacing for this local scripted fixture
        index = 0

        def generate(self, request):
            if request.response_format == "text":
                # Exercise the real report rewriter with a citation-grounded response.
                return LLMGenerateResponse(raw_text=explanation * 2)
            system = request.messages[0].content
            if language == "en":
                assert "English" in system
                assert "thought 使用中文" not in system
            actions = [
                {"name": "note_finding", "args": {"text": explanation, "evidence_ids": [evidence.evidence_id]}},
                {"name": "generate_report", "args": {}},
            ]
            action = actions[min(self.index, len(actions) - 1)]
            self.index += 1
            return LLMGenerateResponse(raw_text=json.dumps({"thought": explanation, "action": action}, ensure_ascii=False))

    controller = AgenticController(
        db=db_session, registry=get_skill_registry(), object_store=get_object_store(),
        agent_run_id=run.agent_run_id, session_id=session.session_id,
        user_goal=session.user_goal, report_language=language, max_steps=2,
        provider_name="mock", persist_raw=False,
    )
    controller.llm = ScriptedProvider()
    # Evidence is seeded to isolate language flow from independent DSP coverage.
    monkeypatch.setattr(controller, "_run_core_chain", lambda: None)
    controller.run()
    messages = AgentMessageRepository(db_session).list_by_run(run.agent_run_id)
    react = [json.loads(m.content) for m in messages if m.message_type.startswith("react_")]
    assert react and all(m["thought"] == explanation for m in react)
    assert all(m["output_language"] == language for m in react)
    reports = ReportRepository(db_session).list_by_session(session.session_id)
    assert reports and reports[-1].language == language
    sections = ReportSectionRepository(db_session).list_by_report(reports[-1].report_id)
    timeline = next(s.content_markdown for s in sections if s.section_type == "reasoning_timeline")
    assert explanation.replace("[EV_bilingual_123]", "EV_bilingual_123") in timeline
    if language == "en":
        assert not re.search(r"[\u4e00-\u9fff]", timeline)
    saved = EvidenceRepository(db_session).list_by_session(session.session_id)
    assert saved == [evidence]
