"""Run language survives prompt retries, native calls and diagnostic gates."""
from __future__ import annotations

import json
import re

import pytest

from agents.agentic_controller import AgenticController, _reasoning_contract, _tool_call_decision_summary
from app.dependencies import get_object_store, get_skill_registry
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.agent_message_repository import AgentMessageRepository
from db.repositories.session_repository import SessionRepository
from reasoning.hypothesis_initializer import build_initial_states
from schemas.llm_schema import LLMGenerateResponse, LLMToolCall


def controller(db, language="en"):
    SessionRepository(db).create(
        session_id="DS_language_run", asset_id="ASSET_test", signal_ids=[],
        user_goal="请诊断行星齿轮箱", blackboard_initialized=False,
    )
    return AgenticController(
        db=db, registry=get_skill_registry(), object_store=get_object_store(),
        agent_run_id="RUN_language_test", session_id="DS_language_run", user_goal="请诊断行星齿轮箱",
        provider_name="mock", report_language=language, max_steps=1, persist_raw=False,
    )


@pytest.mark.parametrize("language", ["zh", "en"])
@pytest.mark.parametrize("native", [False, True])
def test_parse_retry_and_native_call_keep_selected_language(db_session, monkeypatch, language, native):
    c = controller(db_session, language)
    monkeypatch.setattr(c, "_run_core_chain", lambda: None)
    monkeypatch.setattr(c, "_dispatch", lambda *args: {"status": "ok"})
    monkeypatch.setattr(c, "_summary", lambda: {})
    prompts, records = [], []

    def respond(**kwargs):
        prompts.append(kwargs["system_content"])
        if len(prompts) == 1:
            return LLMGenerateResponse(raw_text="invalid JSON")
        if native:
            return LLMGenerateResponse(raw_text="", tool_call=LLMToolCall(name="read_blackboard"))
        return LLMGenerateResponse(raw_text=json.dumps({
            "thought": "Inspect evidence EV_123 at 123.45 Hz." if language == "en" else "核对证据 EV_123 的 123.45 Hz 观测。",
            "action": {"name": "read_blackboard", "args": {}},
        }, ensure_ascii=False))

    monkeypatch.setattr(c, "_call_llm_with_retry", respond)
    monkeypatch.setattr(c, "_record_step", lambda **kwargs: records.append(kwargs))
    c.run()
    assert len(prompts) == 2 and prompts[0] == prompts[1]
    assert ("RUN OUTPUT LANGUAGE: English" if language == "en" else "RUN OUTPUT LANGUAGE: Simplified Chinese") in prompts[0]
    assert "thought 使用中文" not in prompts[0] if language == "en" else True
    assert "最终报告输出语言是中文" not in prompts[0]
    assert bool(re.search(r"[\u4e00-\u9fff]", records[0]["thought"])) == (language == "zh")
    assert records[0]["action"]["name"] == "read_blackboard"


def test_english_contract_and_fallback_preserve_identifiers():
    assert "English" in _reasoning_contract("detailed", "en")
    assert "使用中文" in _reasoning_contract("detailed")
    text = _tool_call_decision_summary(
        raw_text="", action={"name": "call_skill", "args": {"evidence_id": "EV_123"}},
        detail="detailed", max_chars=6000, language="en",
    )
    assert "call_skill" in text and "evidence_id" in text
    assert not re.search(r"[\u4e00-\u9fff]", text)


@pytest.mark.parametrize("language,reason", [
    ("en", "Current evidence cannot distinguish the candidates; additional measurements are required to resolve them."),
    ("zh", "当前证据不可判别，需补测转速与振动信号，并核查各候选故障对应的独立频率族。现有证据不足以给出单一故障定位结论，需要保持审慎。"),
])
def test_ambiguity_gate_accepts_both_languages_without_discriminating_evidence(db_session, language, reason):
    c = controller(db_session, language)
    repo = HypothesisRepository(db_session)
    for state in build_initial_states(c.session_id):
        state.current_score = 0.50 if state.name == "planet_gear_local_fault" else 0.45
        # Isolate the ambiguity gate from the independent member-localization gate.
        state.score_breakdown["member_discrimination"] = "present"
        repo.upsert(state)
    c.history.append({"action": {"name": "generate_report", "args": {}}, "observation": {"status": "ok"}})
    result = c._tool_finalize({
        "top_hypothesis": "planet_gear_local_fault", "severity": "moderate",
        "confidence": "medium", "reasoning": reason,
    }, step_index=1)
    assert result["status"] == "ok", result
    assert c.finalized["undiscriminated_top_k"]
    assert c.finalized["conclusion_status"] != "diagnosed"
    assert c.finalized["reasoning"] == reason
    assert c.finalized["output_language"] == language


def test_english_does_not_bypass_ambiguity_gate(db_session):
    c = controller(db_session)
    repo = HypothesisRepository(db_session)
    for state in build_initial_states(c.session_id):
        state.current_score = 0.50 if state.name == "planet_gear_local_fault" else 0.45
        repo.upsert(state)
    c.history.append({"action": {"name": "generate_report", "args": {}}, "observation": {"status": "ok"}})
    result = c._tool_finalize({
        "top_hypothesis": "planet_gear_local_fault", "severity": "moderate",
        "confidence": "high", "reasoning": "Current evidence cannot distinguish the candidates; additional measurements are required.",
    }, step_index=1)
    assert result["status"] == "precondition_failed"


def test_core_chain_english_records_keep_evidence_and_parameters(db_session, monkeypatch):
    c = controller(db_session)
    monkeypatch.setattr(c, "_tool_call_skill", lambda *args, **kwargs: {
        "status": "ok", "params_used": {"nperseg": 4096, "frequency_hz": 123.45},
        "evidence_ids": ["EV_123"], "new_evidences": [],
    })
    c._run_core_chain()
    rows = AgentMessageRepository(db_session).list_by_run(c.agent_run_id)
    assert len(rows) == len(c._CORE_CHAIN)
    for row in rows:
        payload = json.loads(row.content)
        assert payload["output_language"] == "en"
        assert not re.search(r"[\u4e00-\u9fff]", payload["thought"])
        assert payload["observation_compact"]["evidence_ids"] == ["EV_123"]
    assert all(item["params"]["nperseg"] == 4096 for item in c.core_chain_manifest)
    assert all(item["observation"]["params_used"]["frequency_hz"] == 123.45 for item in c.history)
    # A language change cannot change deterministic coverage or its fingerprint.
    fingerprint = c.core_chain_fingerprint
    c.report_language = "zh"
    c._run_core_chain()
    assert c.core_chain_fingerprint == fingerprint


def test_generated_gate_errors_are_english_in_message_view(db_session):
    c = controller(db_session)
    args = {"top_hypothesis": "planet_gear_local_fault", "severity": "moderate", "confidence": "medium", "reasoning": "More than fifty characters of public diagnostic explanation based on evidence."}
    missing_report = c._tool_finalize(args, 1)
    translated = c._localized_observation_for_message("finalize", missing_report)
    assert not re.search(r"[\u4e00-\u9fff]", translated["error"])
    assert "language='en'" in translated["error"]
    c.history.extend([
        {"action": {"name": "generate_report", "args": {}}, "observation": {"status": "ok"}},
        {"action": {"name": "call_skill", "args": {"name": "envelope_spectrum"}}, "observation": {"status": "ok"}},
    ])
    stale = c._localized_observation_for_message("finalize", c._tool_finalize(args, 2))
    assert not re.search(r"[\u4e00-\u9fff]", stale["error"])
    assert "1 successful skill calls (envelope_spectrum)" in stale["error"]


def test_semantic_messages_include_run_language(db_session):
    c = controller(db_session)
    for state in build_initial_states(c.session_id):
        HypothesisRepository(db_session).upsert(state)
    c._tool_note_finding({"text": "Observed an unresolved modulation pattern.", "evidence_ids": ["EV_123"]}, 1)
    c._tool_update_hypothesis({"name": "planet_gear_local_fault", "delta": 0.01, "reason": "Unresolved modulation requires additional evidence.", "source_chunk_ids": ["RAG_CLAIM::test"]}, 2)
    c.llm = None
    report = c._tool_generate_report({"report_type": "short_summary_report"}, 3)
    assert report["status"] == "ok", report
    rows = AgentMessageRepository(db_session).list_by_run(c.agent_run_id)
    by_type = {row.message_type: json.loads(row.content) for row in rows}
    for kind in ("finding", "hypothesis_update", "report_draft"):
        assert by_type[kind]["output_language"] == "en"
    assert by_type["finding"]["evidence_ids"] == ["EV_123"]
