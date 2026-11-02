"""PR 1.4 regression tests: HypothesisAgent must route evidence through
``evidence_to_hypothesis_mapper.map_evidence_to_hypotheses`` so the planned
context discounts (band_source unknown, tachometer_quality poor,
data_quality poor, variable-speed PSD penalty) actually take effect.

Before the fix, ``HypothesisAgent.update_from_new_evidence`` called the raw
``support_rules_for_evidence`` and bypassed every discount in the mapper —
meaning the system would give over-confident scores when band sources were
unknown or when data quality was poor. These tests pin the discount math at
the mapper layer plus the integration path via ``HypothesisAgent``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from agents.hypothesis_agent import HypothesisAgent
from blackboard.state_manager import BlackboardStateManager
from core.ids import new_asset_id, new_evidence_id, new_session_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.session_repository import SessionRepository
from reasoning.evidence_to_hypothesis_mapper import (
    adjust_strength_by_context,
    map_evidence_to_hypotheses,
)
from schemas.asset_schema import AssetCreateRequest
from schemas.blackboard_schema import BlackboardState
from schemas.evidence_schema import EvidenceObject


def _envelope_evidence(band_source: str, session_id: str = "DS_pr14", matched_reference: str = "planet_spin_frequency_abs") -> EvidenceObject:
    return EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id=session_id,
        evidence_type="envelope_periodic_impulse",
        method="envelope_spectrum",
        confidence_hint=0.9,
        # M1: envelope 按 top_peaks 的 matched_reference 分流, 故 fixture 须带匹配峰才支持具体故障。
        observed={
            "band_source": band_source,
            "top_peaks": [
                {"x_value": 14.2, "amplitude": 1.0, "prominence": 1.0, "matched_reference": matched_reference},
            ],
        },
        supports=[],
        does_not_prove=["fault_location"],
        limitations=["Envelope spectrum depends on band selection"],
        recommended_next_questions=[],
    )


def _psd_evidence(session_id: str = "DS_pr14") -> EvidenceObject:
    return EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id=session_id,
        evidence_type="psd_peak_family",
        method="welch_psd",
        confidence_hint=0.8,
        observed={},
        supports=[],
        does_not_prove=["fault_location"],
        limitations=["Stationary spectrum"],
        recommended_next_questions=[],
    )


# --- Mapper-level discount tests ---------------------------------------------


def test_envelope_unknown_band_discounts_to_06():
    ev = _envelope_evidence(band_source="unknown")
    adjusted = adjust_strength_by_context(
        evidence=ev, base_strength=1.0, quality_state={}
    )
    assert abs(adjusted - 0.6) < 1e-6


def test_envelope_default_band_discounts_to_07():
    ev = _envelope_evidence(band_source="default")
    adjusted = adjust_strength_by_context(
        evidence=ev, base_strength=1.0, quality_state={}
    )
    assert abs(adjusted - 0.7) < 1e-6


def test_envelope_explicit_band_no_discount():
    ev = _envelope_evidence(band_source="spectral_kurtosis")
    adjusted = adjust_strength_by_context(
        evidence=ev, base_strength=1.0, quality_state={}
    )
    assert adjusted == 1.0


def test_data_quality_poor_global_06_discount():
    ev = _envelope_evidence(band_source="spectral_kurtosis")
    adjusted = adjust_strength_by_context(
        evidence=ev,
        base_strength=1.0,
        quality_state={"data_quality": "poor"},
    )
    assert abs(adjusted - 0.6) < 1e-6


def test_variable_speed_psd_evidence_gets_05_discount():
    """Variable-speed flag (recommended_analysis_domain=['order']) on a
    plain PSD evidence must apply the 0.5 discount in the mapper —
    previously this lived as an inline branch in HypothesisAgent."""
    ev = _psd_evidence()
    adjusted = adjust_strength_by_context(
        evidence=ev,
        base_strength=1.0,
        quality_state={"recommended_analysis_domain": ["order"]},
    )
    assert abs(adjusted - 0.5) < 1e-6


def test_variable_speed_envelope_evidence_no_05_discount():
    """The variable-speed PSD discount must NOT apply to envelope evidence
    (envelope is a valid order-domain alternative)."""
    ev = _envelope_evidence(band_source="spectral_kurtosis")
    adjusted = adjust_strength_by_context(
        evidence=ev,
        base_strength=1.0,
        quality_state={"recommended_analysis_domain": ["order"]},
    )
    assert adjusted == 1.0


def test_map_evidence_returns_discounted_strengths():
    """M1 + 折扣端到端: envelope 按匹配峰分流后, planet 支持 =
    base(0.55, planet_spin family) × prom_factor(1.0, 单峰) × unknown_band 折扣(0.6) = 0.33。"""
    ev = _envelope_evidence(band_source="unknown")
    mapping = map_evidence_to_hypotheses(ev, quality_state={})
    supports = mapping["supports"]
    planet = next(
        s for s in supports if s["hypothesis"] == "planet_gear_local_fault"
    )
    assert abs(planet["strength"] - 0.33) < 1e-6


def test_map_evidence_gmf_pattern_weak_on_local_fault():
    """M6: ``gmf_sideband_pattern`` 主要支持 carrier_modulation_only(0.60),
    仅弱支持具体局部故障(0.20)。0.20 < 0.35 ceiling, 故不再触发截断。"""
    ev = EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id="DS_pr14",
        evidence_type="gmf_sideband_pattern",
        method="welch_psd_sideband",
        confidence_hint=1.0,
        observed={},
        supports=[],
        does_not_prove=["fault_location"],
        limitations=["gmf sidebands cannot localise"],
        recommended_next_questions=[],
    )
    mapping = map_evidence_to_hypotheses(ev, quality_state={})
    planet = next(
        s for s in mapping["supports"] if s["hypothesis"] == "planet_gear_local_fault"
    )
    carrier = next(
        s for s in mapping["supports"] if s["hypothesis"] == "carrier_modulation_only"
    )
    assert abs(planet["strength"] - 0.20) < 1e-6
    assert abs(carrier["strength"] - 0.60) < 1e-6


# --- HypothesisAgent integration tests ---------------------------------------


def _make_session(db_session, sample_asset_payload, *, suffix: str) -> str:
    asset_id = new_asset_id()
    AssetRepository(db_session).create(asset_id, AssetCreateRequest(**sample_asset_payload))
    session_id = new_session_id()
    SessionRepository(db_session).create(
        session_id=session_id,
        asset_id=asset_id,
        signal_ids=[],
        user_goal=f"pr14_{suffix}",
        blackboard_initialized=True,
    )
    return asset_id, session_id


def _seed_blackboard(db_session, *, session_id: str, asset_id: str, quality_state: dict | None = None):
    state = BlackboardState(
        session_id=session_id,
        asset_id=asset_id,
        quality_state=quality_state or {},
    )
    BlackboardStateManager(BlackboardRepository(db_session)).initialize(state)


def test_hypothesis_agent_applies_unknown_band_discount(db_session, sample_asset_payload):
    # Clean band source baseline.
    asset_id_a, sid_clean = _make_session(db_session, sample_asset_payload, suffix="clean")
    _seed_blackboard(db_session, session_id=sid_clean, asset_id=asset_id_a)
    ev_clean = _envelope_evidence(band_source="spectral_kurtosis", session_id=sid_clean)
    EvidenceRepository(db_session).create_many([ev_clean])
    HypothesisAgent(db_session).update_from_new_evidence(sid_clean, [ev_clean.evidence_id])
    clean_planet = next(
        h for h in HypothesisRepository(db_session).list_by_session(sid_clean)
        if h.name == "planet_gear_local_fault"
    )

    # Unknown-band session must score strictly lower for planet_gear_local_fault.
    asset_id_b, sid_unknown = _make_session(db_session, sample_asset_payload, suffix="unknown")
    _seed_blackboard(db_session, session_id=sid_unknown, asset_id=asset_id_b)
    ev_unknown = _envelope_evidence(band_source="unknown", session_id=sid_unknown)
    EvidenceRepository(db_session).create_many([ev_unknown])
    HypothesisAgent(db_session).update_from_new_evidence(sid_unknown, [ev_unknown.evidence_id])
    unknown_planet = next(
        h for h in HypothesisRepository(db_session).list_by_session(sid_unknown)
        if h.name == "planet_gear_local_fault"
    )

    assert unknown_planet.current_score < clean_planet.current_score, (
        f"unknown={unknown_planet.current_score}, clean={clean_planet.current_score}"
    )


def test_hypothesis_agent_applies_data_quality_poor_discount(db_session, sample_asset_payload):
    asset_id_a, sid_clean = _make_session(db_session, sample_asset_payload, suffix="clean_q")
    _seed_blackboard(db_session, session_id=sid_clean, asset_id=asset_id_a)
    ev_clean = _envelope_evidence(band_source="spectral_kurtosis", session_id=sid_clean)
    EvidenceRepository(db_session).create_many([ev_clean])
    HypothesisAgent(db_session).update_from_new_evidence(sid_clean, [ev_clean.evidence_id])
    clean_planet = next(
        h for h in HypothesisRepository(db_session).list_by_session(sid_clean)
        if h.name == "planet_gear_local_fault"
    )

    asset_id_b, sid_poor = _make_session(db_session, sample_asset_payload, suffix="poor_q")
    _seed_blackboard(
        db_session,
        session_id=sid_poor,
        asset_id=asset_id_b,
        quality_state={"data_quality": "poor"},
    )
    ev_poor = _envelope_evidence(band_source="spectral_kurtosis", session_id=sid_poor)
    EvidenceRepository(db_session).create_many([ev_poor])
    HypothesisAgent(db_session).update_from_new_evidence(sid_poor, [ev_poor.evidence_id])
    poor_planet = next(
        h for h in HypothesisRepository(db_session).list_by_session(sid_poor)
        if h.name == "planet_gear_local_fault"
    )

    assert poor_planet.current_score < clean_planet.current_score, (
        f"poor_quality={poor_planet.current_score}, clean={clean_planet.current_score}"
    )
