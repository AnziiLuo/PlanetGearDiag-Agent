"""按假设纵切证据链视图（reasoning.hypothesis_evidence_map, 方案 C）单元测试。

契约见 故障可解释性证据链.md §2.1：分数降序、breakdown/badges 派生、
支持/反证证据卡含边强度与 mapper 路由理由、observed 摘要提取。
"""
from __future__ import annotations

from agents.hypothesis_agent import HypothesisAgent
from blackboard.state_manager import BlackboardStateManager
from core.ids import new_asset_id, new_evidence_id, new_session_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.session_repository import SessionRepository
from reasoning.hypothesis_evidence_map import build_hypothesis_evidence_map
from schemas.asset_schema import AssetCreateRequest
from schemas.blackboard_schema import BlackboardState
from schemas.evidence_schema import EvidenceObject


def _ev(session_id, evidence_type, method, observed, confidence_hint=0.8) -> EvidenceObject:
    return EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id=session_id,
        evidence_type=evidence_type,
        method=method,
        confidence_hint=confidence_hint,
        observed=observed,
        supports=[],
        does_not_prove=[],
        limitations=[],
        recommended_next_questions=[],
    )


def _seed_session(db_session, sample_asset_payload) -> str:
    asset_id = new_asset_id()
    AssetRepository(db_session).create(asset_id, AssetCreateRequest(**sample_asset_payload))
    sid = new_session_id()
    SessionRepository(db_session).create(
        session_id=sid, asset_id=asset_id, signal_ids=[], user_goal="evidence map test", blackboard_initialized=True
    )
    BlackboardStateManager(BlackboardRepository(db_session)).initialize(
        BlackboardState(session_id=sid, asset_id=asset_id, quality_state={})
    )
    return sid


def test_evidence_map_contract(db_session, sample_asset_payload):
    sid = _seed_session(db_session, sample_asset_payload)
    evs = [
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {"best_spacing_match": "carrier_frequency"}),
        _ev(
            sid,
            "envelope_periodic_impulse",
            "envelope_spectrum",
            {
                "band_source": "theoretical_reference",
                "band_confidence": 0.8,
                "band_role": "impulsive_candidate",
                "selected_band": [6950.0, 7450.0],
                "top_peaks": [
                    {"x_value": 15.144, "amplitude": 2.0, "prominence": 2.0, "matched_reference": "sun_relative_to_carrier", "relative_error": 0.0001},
                    {"x_value": 30.3, "amplitude": 0.5, "prominence": 0.5, "matched_reference": None},
                ],
                "family_summary": [
                    {"name": "sun_relative_to_carrier", "spacing_hz": 15.14, "harmonics_found": [1, 2, 3], "amplitudes": [2.0, 0.8, 0.4], "family_completeness": 3, "shape": "irregular"},
                ],
            },
        ),
        _ev(sid, "baseline_impulsiveness", "baseline_impulsiveness_check", {"impulsiveness_band": "low", "kurtosis": 3.0}),
    ]
    EvidenceRepository(db_session).create_many(evs)
    HypothesisAgent(db_session).update_from_new_evidence(sid, [e.evidence_id for e in evs])

    result = build_hypothesis_evidence_map(db_session, sid)
    assert result["session_id"] == sid
    hyps = result["hypotheses"]
    assert len(hyps) == len(HypothesisRepository(db_session).list_by_session(sid))
    # 分数降序
    scores = [h["current_score"] for h in hyps]
    assert scores == sorted(scores, reverse=True)

    by_name = {h["name"]: h for h in hyps}
    sun = by_name["sun_gear_local_fault"]
    # breakdown 契约键
    assert "support_sum" in sun["breakdown"] and "prior" in sun["breakdown"]
    # 支持证据卡: envelope 证据在列, 摘要含频带/匹配峰/族
    sun_cards = {c["evidence_id"]: c for c in sun["supporting"]}
    env_card = next(c for c in sun_cards.values() if c["evidence_type"] == "envelope_periodic_impulse")
    assert env_card["summary"]["band"] == [6950.0, 7450.0]
    peak0 = env_card["summary"]["matched_peaks"][0]
    assert peak0["ref"] == "sun_relative_to_carrier"
    # 语义分类 (确定性词典, 供前端上色/本卡解读): f_srel = 成员唯一线
    assert peak0["kind"] == "member_line_sun"
    fam0 = env_card["summary"]["families"][0]
    assert fam0["completeness"] == 3
    assert fam0["kind"] == "member_line_sun" and fam0["reading"] == "irregular"
    # 边强度/路由理由来自 evidence_graph_edges (HypothesisAgent 更新时写入)
    assert env_card["edge_weight"] is not None and env_card["edge_weight"] > 0
    assert isinstance(env_card["edge_rationale"], str) and env_card["edge_rationale"]
    # 徽章: 成员判别状态是局部故障必有的审计键
    badge_keys = {b["key"] for b in sun["badges"]}
    assert "member_discrimination" in badge_keys


def test_evidence_map_empty_session(db_session, sample_asset_payload):
    """无证据 session: 假设仍列出 (prior 态), 证据卡为空, 不抛错。"""
    sid = _seed_session(db_session, sample_asset_payload)
    HypothesisAgent(db_session).initialize_session(sid)
    result = build_hypothesis_evidence_map(db_session, sid)
    assert len(result["hypotheses"]) >= 15
    assert all(h["supporting"] == [] and h["contradicting"] == [] for h in result["hypotheses"])
