"""多频带包络谱交叉验证 — 聚合 evidence 单元测试 (多频带包络谱交叉验证_修订方案.md §7.1)。

验证 ``AgenticController._aggregate_envelope_multiband_evidence``:
- 按 matched_reference 跨带分组, 输出纯事实 (band_count / sources / observed_peaks_hz);
- **不产 consistency_score, 不写 supports** (判别仍由 mapper M1 处理, 避免双计刷分);
- 未匹配但显著的峰跨带聚类进 dominant_unmatched_peaks (保留替代解释);
- envelope 证据 < 2 条时不聚合 (返回 None)。

聚合方法依赖 ``self.evidence_repo`` / ``self.session_id``, 用轻量 stub self 调用真实函数 +
真实 EvidenceRepository (真 DB 落库), 不构造完整 controller。
"""
from __future__ import annotations

from agents.agentic_controller import AgenticController
from core.ids import new_evidence_id, new_session_id
from db.repositories.evidence_repository import EvidenceRepository
from reasoning.evidence_to_hypothesis_mapper import map_evidence_to_hypotheses
from schemas.evidence_schema import EvidenceObject


def _envelope_ev(session_id, band_label, selected_band, peaks, *, band_source, sk_best_score=None):
    """peaks: [(x_value, matched_reference|None, matched_reference_hz|None, relative_error|None)]
    顺序即峰强度降序 (idx<3 → 该带 top3)。"""
    top_peaks = []
    for i, (xv, ref, ref_hz, rel) in enumerate(peaks):
        amp = max(0.1, 2.0 - 0.3 * i)
        top_peaks.append({
            "x_value": xv,
            "amplitude": amp,
            "prominence": amp,
            "matched_reference": ref,
            "matched_reference_hz": ref_hz,
            "relative_error": rel,
        })
    obs = {
        "top_peaks": top_peaks,
        "selected_band": selected_band,
        "band_source": band_source,
        "sk_best_score": sk_best_score,
    }
    return EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id=session_id,
        evidence_type="envelope_periodic_impulse",
        method="envelope_spectrum",
        confidence_hint=0.75,
        observed=obs,
    )


class _Stub:
    """最小 self: 聚合方法只用到这三个属性。"""

    _ENVELOPE_EVIDENCE_TYPES = AgenticController._ENVELOPE_EVIDENCE_TYPES

    def __init__(self, session_id, evidence_repo):
        self.session_id = session_id
        self.evidence_repo = evidence_repo


def _aggregate(db_session, evidences, band_results):
    repo = EvidenceRepository(db_session)
    repo.create_many(evidences)
    sid = evidences[0].session_id
    stub = _Stub(sid, repo)
    return AgenticController._aggregate_envelope_multiband_evidence(stub, band_results)


def test_aggregate_multiband_groups_by_matched_reference(db_session):
    sid = new_session_id()
    e1 = _envelope_ev(
        sid, "theoretical_gmf_mesh_band", [193.0, 321.0],
        [(7.30, "planet_local_fault", 7.15, 0.021), (30.34, "sun_local_fault", 30.29, 0.002)],
        band_source="theoretical_reference",
    )
    e2 = _envelope_ev(
        sid, "spectral_kurtosis_resonance_band", [195.0, 234.0],
        [(7.58, "planet_local_fault", 7.15, 0.060)],
        band_source="spectral_kurtosis", sk_best_score=2.14,
    )
    band_results = [
        {"band_label": "theoretical_gmf_mesh_band", "evidence_ids": [e1.evidence_id]},
        {"band_label": "spectral_kurtosis_resonance_band", "evidence_ids": [e2.evidence_id]},
    ]
    agg = _aggregate(db_session, [e1, e2], band_results)

    assert agg is not None
    assert agg.evidence_type == "envelope_multiband_consistency"
    assert agg.method == "envelope_spectrum_multiband"
    obs = agg.observed
    assert obs["total_band_count"] == 2

    by_ref = {r["reference"]: r for r in obs["stable_matched_references"]}
    planet = by_ref["planet_local_fault"]
    assert planet["band_count"] == 2          # 跨两带稳定
    assert planet["total_band_count"] == 2
    assert set(planet["sources"]) == {"theoretical_reference", "spectral_kurtosis"}
    assert planet["observed_peaks_hz"] == [7.3, 7.58]
    assert abs(planet["max_relative_error"] - 0.060) < 1e-9
    assert planet["min_sk_best_score"] == 2.14   # 只有 SK 带带分
    assert planet["is_top3_in_any_band"] is True

    # sun 只在理论带出现一次
    assert by_ref["sun_local_fault"]["band_count"] == 1
    # 排序: 跨带多的在前
    assert obs["stable_matched_references"][0]["reference"] == "planet_local_fault"


def test_aggregate_multiband_no_support_to_hypotheses(db_session):
    """聚合 evidence 不带 supports; mapper 对它也不产任何 support (不参与评分)。"""
    sid = new_session_id()
    e1 = _envelope_ev(sid, "band_a", [193.0, 321.0], [(7.30, "planet_local_fault", 7.15, 0.02)],
                      band_source="theoretical_reference")
    e2 = _envelope_ev(sid, "band_b", [195.0, 234.0], [(7.58, "planet_local_fault", 7.15, 0.06)],
                      band_source="spectral_kurtosis", sk_best_score=2.1)
    band_results = [
        {"band_label": "band_a", "evidence_ids": [e1.evidence_id]},
        {"band_label": "band_b", "evidence_ids": [e2.evidence_id]},
    ]
    agg = _aggregate(db_session, [e1, e2], band_results)

    assert agg.supports == []
    assert agg.refutes == []
    mapped = map_evidence_to_hypotheses(agg, quality_state={})
    assert mapped["supports"] == []
    assert mapped["refutes"] == []


def test_aggregate_multiband_records_unmatched_stable_peak(db_session):
    """未匹配但显著的峰 (10.0Hz) 跨两带 → dominant_unmatched_peaks band_count=2。"""
    sid = new_session_id()
    e1 = _envelope_ev(sid, "band_a", [193.0, 321.0],
                      [(10.02, None, None, None), (7.30, "planet_local_fault", 7.15, 0.02)],
                      band_source="theoretical_reference")
    e2 = _envelope_ev(sid, "band_b", [195.0, 234.0],
                      [(10.05, None, None, None)],
                      band_source="spectral_kurtosis", sk_best_score=2.1)
    band_results = [
        {"band_label": "band_a", "evidence_ids": [e1.evidence_id]},
        {"band_label": "band_b", "evidence_ids": [e2.evidence_id]},
    ]
    agg = _aggregate(db_session, [e1, e2], band_results)

    unmatched = agg.observed["dominant_unmatched_peaks"]
    assert unmatched, "应记录未匹配但稳定的峰"
    top = unmatched[0]
    assert top["band_count"] == 2          # 10.0 ±0.5Hz 桶跨两带
    assert abs(top["frequency_hz"] - 10.0) < 0.2


def test_aggregate_multiband_skipped_when_single_band(db_session):
    """只有 1 条 envelope 证据 → 不聚合, 返回 None, 不落库。"""
    sid = new_session_id()
    e1 = _envelope_ev(sid, "band_a", [193.0, 321.0], [(7.30, "planet_local_fault", 7.15, 0.02)],
                      band_source="theoretical_reference")
    band_results = [{"band_label": "band_a", "evidence_ids": [e1.evidence_id]}]
    agg = _aggregate(db_session, [e1], band_results)
    assert agg is None


def test_aggregate_multiband_has_no_consistency_score(db_session):
    """回归守卫: 修订方案明确删除固定评分, observed 不得出现 consistency_score / band_confidence。"""
    sid = new_session_id()
    e1 = _envelope_ev(sid, "band_a", [193.0, 321.0], [(7.30, "planet_local_fault", 7.15, 0.02)],
                      band_source="theoretical_reference")
    e2 = _envelope_ev(sid, "band_b", [195.0, 234.0], [(7.58, "planet_local_fault", 7.15, 0.06)],
                      band_source="spectral_kurtosis", sk_best_score=2.1)
    band_results = [
        {"band_label": "band_a", "evidence_ids": [e1.evidence_id]},
        {"band_label": "band_b", "evidence_ids": [e2.evidence_id]},
    ]
    agg = _aggregate(db_session, [e1, e2], band_results)
    obs = agg.observed
    assert "consistency_score" not in obs
    assert "stability_level" not in obs
    for r in obs["stable_matched_references"]:
        assert "band_confidence" not in r
        assert "consistency_score" not in r
