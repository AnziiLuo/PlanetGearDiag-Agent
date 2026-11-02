from copy import deepcopy
from pathlib import Path
import re

import pytest
import yaml
from fastapi import FastAPI

from agents.critic_agent import CriticAgent
from app.api.routes_hypotheses import get_evidence_graph, list_hypotheses
from db.repositories.evidence_graph_repository import EvidenceGraphRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from reasoning.hypothesis_initializer import build_initial_states
from reasoning.localization import localize_system_payload, localize_system_text
from report.report_outline_builder import ReportOutlineBuilder
from report.report_section_builder import ReportSectionBuilder


def test_localized_view_preserves_ids_scores_sources_and_unknown_text():
    source = {
        "name": "gear_config_is_correct", "current_score": 0.471,
        "supporting_evidence_ids": ["EV_123"],
        "assumptions": ["gear_config_is_correct"],
        "missing_evidence": ["GMF-related evidence", "用户自定义证据缺口"],
        "edge_rationale": "GMF 附近存在边带结构",
        "agent_messages": [{"content": "GMF 附近存在边带结构"}],
        "goal": "GMF 附近存在边带结构",
    }
    before = deepcopy(source)
    en = localize_system_payload(source, "en")
    zh = localize_system_payload(source, "zh")
    assert en["edge_rationale"] == "Sideband structure near the GMF"
    assert zh["assumptions"] == ["齿轮构型正确"]
    assert en["name"] == zh["name"] == source["name"]
    assert en["current_score"] == zh["current_score"] == 0.471
    assert en["supporting_evidence_ids"] == ["EV_123"]
    assert en["goal"] == source["goal"]
    assert en["agent_messages"] == source["agent_messages"]
    assert en["missing_evidence"][1] == "用户自定义证据缺口"
    assert source == before
    with pytest.raises(ValueError):
        localize_system_payload(source, "fr")


def test_all_ontology_rationales_have_english_translations():
    root = Path(__file__).parents[2]
    ontology = yaml.safe_load((root / "configs/evidence_ontology.yaml").read_text(encoding="utf-8"))
    for item in ontology["evidence_types"].values():
        translated = localize_system_text(item["description"], "en")
        assert not re.search(r"[\u4e00-\u9fff]", translated), translated


def test_template_keeps_numeric_literals_and_hypothesis_identifier():
    source = "envelope_periodic_impulse 对具体故障 planet_gear_local_fault 强度被截断为 0.35"
    translated = localize_system_text(source, "en")
    assert translated == "envelope_periodic_impulse support strength for specific fault planet_gear_local_fault is capped at 0.35"
    assert localize_system_text(translated, "zh") == source
    assert localize_system_text("用户原文: " + source, "en").startswith("用户原文: ")


def test_hypothesis_routes_and_critic_do_not_change_stored_state(db_session):
    states = build_initial_states("DS_locale")
    for state in states:
        state.current_score = 0.8
        state.confidence_level = "high"
        HypothesisRepository(db_session).upsert(state)
    graph = EvidenceGraphRepository(db_session)
    edge = graph.add_edge(session_id="DS_locale", source_type="evidence", source_id="EV_locale",
                          target_type="hypothesis", target_id=states[0].hypothesis_id,
                          relation="supports", weight=0.35, rationale="GMF 附近存在边带结构")
    before = [s.model_dump() for s in HypothesisRepository(db_session).list_by_session("DS_locale")]
    en = list_hypotheses("DS_locale", db_session, language="en")
    zh = list_hypotheses("DS_locale", db_session, language="zh")
    assert en["hypotheses"][0]["description"] != zh["hypotheses"][0]["description"]
    assert get_evidence_graph("DS_locale", db_session, language="en")["edges"][0]["rationale"] == "Sideband structure near the GMF"
    critic = CriticAgent(db_session).critique_hypothesis_board("DS_locale", language="en")
    assert critic.summary.startswith("Leading hypothesis:")
    assert all(not re.search(r"[\u4e00-\u9fff]", w) for w in critic.overclaim_warnings)
    assert [s.model_dump() for s in HypothesisRepository(db_session).list_by_session("DS_locale")] == before
    assert graph.list_by_session("DS_locale")[0].rationale == edge.rationale


def test_hypothesis_language_http_contract():
    from app.api.routes_hypotheses import router
    app = FastAPI()
    app.include_router(router)
    paths = app.openapi()["paths"]
    for suffix in ("", "/graph", "/evidence-map", "/contradictions"):
        parameters = paths[f"/api/hypotheses/{{session_id}}{suffix}"]["get"]["parameters"]
        language = next(p for p in parameters if p["name"] == "language")
        assert language["in"] == "query"
        assert language["schema"]["enum"] == ["zh", "en"]
        assert language["schema"]["default"] == "zh"


def test_report_matrix_localizes_system_rationale_but_not_audit_messages():
    sections = ReportOutlineBuilder().build_outline("REPORT_en", "default_diagnosis_report", language="en")
    section = next(s for s in sections if s.section_type == "hypothesis_evidence_matrix")
    context = {"language": "en", "hypothesis_evidence_map": {"hypotheses": [{
        "name": "planet_gear_local_fault", "current_score": 0.471,
        "supporting": [{"method": "envelope_spectrum", "edge_weight": 0.35,
                        "edge_rationale": "GMF 附近存在边带结构"}],
    }]},
               "agent_messages": [{"content": "历史中文记录"}]}
    original = deepcopy(context)
    ReportSectionBuilder().build_section(section, context, [])
    assert "Sideband structure near the GMF" in section.content_markdown
    assert "0.471" in section.content_markdown
    assert context == original
    assert localize_system_payload(context, "en")["agent_messages"] == original["agent_messages"]
