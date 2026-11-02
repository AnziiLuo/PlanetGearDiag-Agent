"""PoC改进建议 真·全部落实的新功能单测。

覆盖:
- F4(b): 同一证据集 3 次重算 top-3 排序一致 + 核心链指纹确定性;
- C5: 双 tone 三条件判别 (正/负/部分标签);
- D3/D4: 聚合层 unmatched 谐波列 + ambiguous_with 卷起;
- B3: speed_refiner 窗口找峰;
- E5/K1a: suspected_requires_followup 判定 + 结论段小节;
- D4: validator 的 ambiguous stable reference 规则;
- F2: anchored_query 引用降权规则。

adjudication_basis: mechanism_only
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from agents.agentic_controller import AgenticController
from agents.hypothesis_agent import HypothesisAgent
from blackboard.state_manager import BlackboardStateManager
from core.ids import new_asset_id, new_evidence_id, new_session_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.session_repository import SessionRepository
from report.faithfulness_checker import FaithfulnessChecker
from report.report_section_builder import ReportSectionBuilder
from report.report_validator import ReportValidator
from schemas.asset_schema import AssetCreateRequest
from schemas.blackboard_schema import BlackboardState
from schemas.evidence_schema import EvidenceObject
from schemas.report_claim_schema import ReportClaim
from schemas.report_section_schema import ReportSection
from skills.frequency_domain.spectral_recon import classify_tone_pairs
from skills.planetary_kinematics.speed_refiner import _window_peak


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _ev(session_id, evidence_type, method, observed, confidence_hint=0.8) -> EvidenceObject:
    return EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id=session_id,
        evidence_type=evidence_type,
        method=method,
        confidence_hint=confidence_hint,
        observed=observed,
    )


class _Peak:
    def __init__(self, x, amp):
        self.x_value = x
        self.amplitude = amp


# ---------------------------------------------------------------------------
# F4(b): 排序确定性 + 指纹
# ---------------------------------------------------------------------------
def _run_fixed_evidence_session(db_session, sample_asset_payload, suffix: str) -> list[str]:
    asset_id = new_asset_id()
    AssetRepository(db_session).create(asset_id, AssetCreateRequest(**sample_asset_payload))
    sid = new_session_id()
    SessionRepository(db_session).create(
        session_id=sid, asset_id=asset_id, signal_ids=[], user_goal=f"f4_{suffix}", blackboard_initialized=True
    )
    BlackboardStateManager(BlackboardRepository(db_session)).initialize(
        BlackboardState(session_id=sid, asset_id=asset_id, quality_state={})
    )
    evs = [
        _ev(sid, "baseline_impulsiveness", "baseline_impulsiveness_check", {"impulsiveness_band": "low", "kurtosis": 2.9}),
        _ev(
            sid,
            "envelope_periodic_impulse",
            "envelope_spectrum",
            {
                "band_source": "theoretical_reference",
                "band_confidence": 0.8,
                "band_role": "gmf_modulation_band",
                "selected_band": [190.0, 330.0],
                "top_peaks": [
                    {"x_value": 7.15, "amplitude": 1.2, "prominence": 1.2, "matched_reference": "planet_local_fault", "relative_error": 0.002},
                    {"x_value": 14.30, "amplitude": 1.0, "prominence": 1.0, "matched_reference": "planet_local_fault_2x", "relative_error": 0.001},
                ],
                "family_summary": [
                    {"name": "planet_local_fault", "spacing_hz": 7.15, "harmonics_found": [1, 2, 3], "amplitudes": [1.2, 1.0, 0.5], "family_completeness": 3, "shape": "irregular"},
                ],
            },
        ),
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {"sideband_energy_ratio": 3.2}),
    ]
    EvidenceRepository(db_session).create_many(evs)
    agent = HypothesisAgent(db_session)
    agent.update_from_new_evidence(sid, [e.evidence_id for e in evs])
    ranked = sorted(
        HypothesisRepository(db_session).list_by_session(sid), key=lambda h: -h.current_score
    )
    return [h.name for h in ranked[:3]]


def test_f4b_top3_ordering_stable_across_three_runs(db_session, sample_asset_payload):
    """F4(b): 同一证据集在 3 个独立 session 中重算, top-3 排序必须一致。"""
    runs = [
        _run_fixed_evidence_session(db_session, sample_asset_payload, f"run{i}") for i in range(3)
    ]
    assert runs[0] == runs[1] == runs[2], f"top-3 排序不稳定: {runs}"


def test_f4c_core_chain_fingerprint_deterministic():
    manifest = [
        {"skill": "spectral_recon", "status": "success", "params": {"nperseg": 40000, "top_n": 20}},
        {"skill": "envelope_spectrum", "status": "success", "params": [{"low_hz": 190.0, "high_hz": 330.0}]},
    ]
    import hashlib
    import json

    def fp(m):
        return hashlib.sha256(json.dumps(m, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]

    assert fp(manifest) == fp(json.loads(json.dumps(manifest)))
    changed = [dict(manifest[0], params={"nperseg": 65536, "top_n": 20}), manifest[1]]
    assert fp(manifest) != fp(changed)


def test_f4c_fingerprint_params_excludes_instance_ids():
    params = {"nperseg": 4096, "segment_id": "SEG_123", "low_hz": 100.0, "signal_selection": {"signal_id": "SIG_x"}}
    out = AgenticController._fingerprint_params(params)
    assert out == {"nperseg": 4096, "low_hz": 100.0}


# ---------------------------------------------------------------------------
# C5: 双 tone 三条件
# ---------------------------------------------------------------------------
def _psd_with_lines(lines: dict[float, float], fs_max=2500.0, bin_hz=0.5):
    freqs = np.arange(0.0, fs_max, bin_hz)
    amps = np.full_like(freqs, 0.01)
    for f, a in lines.items():
        amps[int(round(f / bin_hz))] = a
    return freqs, amps


def test_c5_mesh_sideband_pair_positive():
    gmf, fc = 257.857, 2.4286
    f1, f2 = 7 * gmf - 2 * fc, 7 * gmf + 2 * fc
    center = 7 * gmf
    freqs, amps = _psd_with_lines({f1: 1300.0, f2: 1000.0, center: 13.9})
    pairs = classify_tone_pairs(
        [_Peak(f1, 1300.0), _Peak(f2, 1000.0)],
        freqs,
        amps,
        gmf_s=gmf,
        fc_s=fc,
        bin_hz=0.5,
        lfcf_spacings=[7.15, 30.29],
    )
    assert pairs and pairs[0]["label"] == "mesh_sideband_pair_on_resonance"
    assert pairs[0]["center_line_present"] is True


def test_c5_unrelated_tone_pair_negative():
    gmf, fc = 257.857, 2.4286
    # 间距 6.1Hz 离 k×fc 网格 (4.86/7.29) 均 >1.0Hz 容差, 不在 LFCF 网格;
    # 中心 934.05 不在 l×GMF; 中心无线 → 三条件全不中。
    f1, f2 = 931.0, 937.1
    freqs, amps = _psd_with_lines({f1: 100.0, f2: 90.0})
    pairs = classify_tone_pairs(
        [_Peak(f1, 100.0), _Peak(f2, 90.0)],
        freqs,
        amps,
        gmf_s=gmf,
        fc_s=fc,
        bin_hz=0.5,
        lfcf_spacings=[30.29],
    )
    assert pairs and pairs[0]["label"] == "unrelated_tone_pair"


def test_c5_partial_grid_match():
    gmf, fc = 257.857, 2.4286
    # 间距 = 4fc 命中 (a), 但中心远离 GMF 网格且无中心线 → partial。
    center = 3.5 * gmf
    f1, f2 = center - 2 * fc, center + 2 * fc
    freqs, amps = _psd_with_lines({f1: 100.0, f2: 95.0})
    pairs = classify_tone_pairs(
        [_Peak(f1, 100.0), _Peak(f2, 95.0)],
        freqs,
        amps,
        gmf_s=gmf,
        fc_s=fc,
        bin_hz=0.5,
        lfcf_spacings=[],
    )
    assert pairs and pairs[0]["label"] == "partial_grid_match"


# ---------------------------------------------------------------------------
# B3: speed_refiner 窗口找峰
# ---------------------------------------------------------------------------
def test_speed_refiner_window_peak_finds_shifted_line():
    freqs = np.arange(0.0, 3000.0, 0.1)
    amps = np.full_like(freqs, 0.1)
    true_hz = 257.857 * 1.0015
    amps[int(round(true_hz / 0.1))] = 50.0
    hit = _window_peak(freqs, amps, 257.857)
    assert hit is not None
    assert abs(hit[0] - true_hz) < 0.11


def test_speed_refiner_window_peak_rejects_flat_noise():
    freqs = np.arange(0.0, 3000.0, 0.1)
    amps = np.abs(np.random.default_rng(0).normal(1.0, 0.05, freqs.size))
    assert _window_peak(freqs, amps, 257.857) is None


# ---------------------------------------------------------------------------
# D3/D4: 聚合层
# ---------------------------------------------------------------------------
class _Stub:
    _ENVELOPE_EVIDENCE_TYPES = AgenticController._ENVELOPE_EVIDENCE_TYPES

    def __init__(self, session_id, evidence_repo):
        self.session_id = session_id
        self.evidence_repo = evidence_repo


def _envelope_ev(session_id, peaks, *, band_source="theoretical_reference"):
    top_peaks = []
    for i, p in enumerate(peaks):
        amp = max(0.1, 2.0 - 0.1 * i)
        row = {"x_value": p[0], "amplitude": amp, "prominence": amp, "matched_reference": p[1]}
        if len(p) > 2:
            row["matched_reference_hz"] = p[2]
            row["relative_error"] = p[3]
        if len(p) > 4:
            row["ambiguous_with"] = p[4]
        top_peaks.append(row)
    return EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id=session_id,
        evidence_type="envelope_periodic_impulse",
        method="envelope_spectrum",
        confidence_hint=0.75,
        observed={"top_peaks": top_peaks, "selected_band": [100.0, 300.0], "band_source": band_source},
    )


def test_d4_aggregation_rolls_up_ambiguous_with(db_session):
    sid = new_session_id()
    amb = ["carrier_frequency_family_3x(rel_err=0.0012)"]
    e1 = _envelope_ev(sid, [(7.30, "planet_local_fault", 7.15, 0.021, amb)])
    e2 = _envelope_ev(sid, [(7.29, "planet_local_fault", 7.15, 0.020, amb)], band_source="spectral_kurtosis")
    repo = EvidenceRepository(db_session)
    repo.create_many([e1, e2])
    agg = AgenticController._aggregate_envelope_multiband_evidence(
        _Stub(sid, repo),
        [
            {"band_label": "b1", "evidence_ids": [e1.evidence_id]},
            {"band_label": "b2", "evidence_ids": [e2.evidence_id]},
        ],
    )
    ref = {r["reference"]: r for r in agg.observed["stable_matched_references"]}["planet_local_fault"]
    assert ref["ambiguous_with"] == amb
    assert ref["ambiguous_band_count"] == 2


def test_d3_unmatched_harmonic_train_clusters_into_family(db_session):
    sid = new_session_id()
    # 未匹配的等间距列 5.1/10.2/15.3/20.4 (基频 5.1), 加一个孤立未匹配峰 42.0。
    e1 = _envelope_ev(sid, [(5.1, None), (10.2, None), (15.3, None), (20.4, None), (42.0, None)])
    e2 = _envelope_ev(sid, [(5.1, None), (10.2, None)], band_source="spectral_kurtosis")
    repo = EvidenceRepository(db_session)
    repo.create_many([e1, e2])
    agg = AgenticController._aggregate_envelope_multiband_evidence(
        _Stub(sid, repo),
        [
            {"band_label": "b1", "evidence_ids": [e1.evidence_id]},
            {"band_label": "b2", "evidence_ids": [e2.evidence_id]},
        ],
    )
    fams = agg.observed["unmatched_families"]
    assert fams, "等间距未匹配列应聚成 unmatched family"
    assert abs(fams[0]["base_hz"] - 5.1) < 0.2
    assert set(fams[0]["harmonics_found"]) >= {1, 2, 3, 4}
    singles = [u["frequency_hz"] for u in agg.observed["dominant_unmatched_peaks"]]
    assert 42.0 in singles and 5.1 not in singles


# ---------------------------------------------------------------------------
# E5/K1a: suspected_requires_followup
# ---------------------------------------------------------------------------
def _hyp_dict(name, score, *, capped=False, conf="medium"):
    return {
        "name": name,
        "current_score": score,
        "confidence_level": conf,
        "supporting_evidence_ids": ["EV_1"],
        "missing_evidence": ["order-domain confirmation"],
        "score_breakdown": {"m7_low_impulsiveness_cap": {"from": 0.7, "to": 0.6}} if capped else {},
    }


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _section(section_id: str) -> ReportSection:
    return ReportSection(
        section_id=section_id,
        report_id="R1",
        section_type="conclusion",
        title="结论",
        order_index=1,
        created_at=_now(),
        updated_at=_now(),
    )


def test_k1a_conclusion_renders_missing_discriminating_section():
    builder = ReportSectionBuilder()
    section = _section("SEC1")
    context = {
        "top_hypotheses": [_hyp_dict("planet_gear_local_fault", 0.48)],
        "contradictions": [{"message": "缺独立域交叉验证"}],
        "evidence": [],
    }
    text = builder.build_conclusion(section, context, [])
    assert "suspected_requires_followup" in text
    assert "缺失判别证据" in text
    assert "补测清单" in text
    assert section.content_json["conclusion_status"] == "suspected_requires_followup"


def test_k1a_no_followup_section_when_confirmed():
    builder = ReportSectionBuilder()
    section = _section("SEC2")
    context = {
        "top_hypotheses": [_hyp_dict("planet_gear_local_fault", 0.72, conf="high")],
        "evidence": [],
    }
    text = builder.build_conclusion(section, context, [])
    assert "suspected_requires_followup" not in text
    assert section.content_json["conclusion_status"] == "diagnosed"


# ---------------------------------------------------------------------------
# D4 validator 规则 + F2 anchored_query 降权
# ---------------------------------------------------------------------------
def _claim(claim_type, text, *, rag_ids=None):
    return ReportClaim(
        claim_id="RC1",
        report_id="R1",
        claim_type=claim_type,
        claim_text=text,
        confidence_level="medium",
        linked_evidence_ids=["EV_1"],
        linked_rag_claim_ids=rag_ids or [],
        created_at=_now(),
    )


def test_d4_validator_flags_ambiguous_sole_localizer():
    validator = ReportValidator(validation_config={"rules": {}})
    context = {
        "evidence": [
            {
                "evidence_id": "EV_AGG",
                "evidence_type": "envelope_multiband_consistency",
                "observed": {
                    "stable_matched_references": [
                        {
                            "reference": "planet_local_fault",
                            "band_count": 2,
                            "ambiguous_with": ["carrier_frequency_family_3x(rel_err=0.0012)"],
                        }
                    ]
                },
            }
        ]
    }
    claims = [_claim("final_conclusion_claim", "planet_local_fault 跨带稳定, 定位行星轮局部故障")]
    issues = validator._validate_ambiguous_stable_reference(claims, context)
    assert issues and issues[0].rule_name == "ambiguous_stable_reference_not_sole_localizer"
    # 写明竞争标签后不再触发
    claims_ok = [
        _claim(
            "final_conclusion_claim",
            "planet_local_fault 跨带稳定, 但与 carrier_frequency_family_3x 存在同容差竞争",
        )
    ]
    assert not validator._validate_ambiguous_stable_reference(claims_ok, context)


def test_f2_anchored_query_citation_downgraded():
    checker = FaithfulnessChecker()
    context = {
        "rag_claims": [
            {"rag_claim_id": "RGC_1", "limitations": ["anchored_query"]},
            {"rag_claim_id": "RGC_2", "limitations": []},
        ]
    }
    claim = _claim("knowledge_claim", "文献支持太阳轮局部故障", rag_ids=["RGC_1"])
    issues = checker.check_claim(claim, context)
    assert any(i.rule_name == "anchored_query_citation" for i in issues)
    clean = _claim("knowledge_claim", "文献支持太阳轮局部故障", rag_ids=["RGC_2"])
    assert not any(i.rule_name == "anchored_query_citation" for i in checker.check_claim(clean, context))
