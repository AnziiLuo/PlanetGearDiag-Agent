"""多频带包络谱交叉验证 — 集成测试 (修订方案 §7.2)。

合成信号: 载波 ≈257 Hz (GMF) 被 7.15 Hz (planet_local_fault) 幅值调制。
验证真实 DSP 链路:
- 理论 GMF band 与 SK/FK 风格的窄带都能从包络谱检出 ≈7.15 Hz 主峰;
- 把两带 evidence (按邻近度标注 matched_reference) 喂聚合方法 →
  stable_matched_references 含 planet_local_fault 且跨 2 带;
- 聚合 observed 不含 consistency_score (防回归到固定评分)。
"""
from __future__ import annotations

import numpy as np

from agents.agentic_controller import AgenticController
from core.ids import new_evidence_id, new_session_id
from db.repositories.evidence_repository import EvidenceRepository
from dsp.envelope import envelope_spectrum
from schemas.evidence_schema import EvidenceObject

FAULT_HZ = 7.15
GMF_HZ = 257.43


def _synth_signal():
    fs = 20000.0
    duration = 60.0
    t = np.arange(0.0, duration, 1.0 / fs)
    carrier = np.sin(2.0 * np.pi * GMF_HZ * t)
    modulation = 1.0 + 0.5 * np.sin(2.0 * np.pi * FAULT_HZ * t)
    rng = np.random.default_rng(0)
    noise = 0.05 * rng.standard_normal(t.size)
    return modulation * carrier + noise, fs


def _dominant_low_peak(result, fmin=2.0, fmax=40.0):
    freqs = np.asarray(result.envelope_spectrum.x_values)
    amps = np.asarray(result.envelope_spectrum.y_values)
    mask = (freqs >= fmin) & (freqs <= fmax)
    idx = np.argmax(amps[mask])
    return float(freqs[mask][idx])


def _ev_from_result(sid, result, band_source, peak_hz, sk_best_score=None):
    rel = abs(peak_hz - FAULT_HZ) / FAULT_HZ
    matched = "planet_local_fault" if rel < 0.05 else None
    obs = {
        "top_peaks": [{
            "x_value": peak_hz, "amplitude": 1.0, "prominence": 1.0,
            "matched_reference": matched, "matched_reference_hz": FAULT_HZ if matched else None,
            "relative_error": rel if matched else None,
        }],
        "selected_band": result.selected_band,
        "band_source": band_source,
        "sk_best_score": sk_best_score,
    }
    return EvidenceObject(
        evidence_id=new_evidence_id(), session_id=sid,
        evidence_type="envelope_periodic_impulse", method="envelope_spectrum",
        confidence_hint=0.75, observed=obs,
    )


class _Stub:
    _ENVELOPE_EVIDENCE_TYPES = AgenticController._ENVELOPE_EVIDENCE_TYPES

    def __init__(self, sid, repo):
        self.session_id = sid
        self.evidence_repo = repo


def test_multiband_detects_fault_modulation_across_bands(db_session):
    signal, fs = _synth_signal()

    # 理论 GMF 啮合带 与 一条更窄的 "SK 风格" 共振带, 两者都应解出 7.15Hz 调制。
    theory = envelope_spectrum(signal, fs, low_hz=0.75 * GMF_HZ, high_hz=1.25 * GMF_HZ)
    sk_band = envelope_spectrum(signal, fs, low_hz=230.0, high_hz=290.0)

    peak_theory = _dominant_low_peak(theory)
    peak_sk = _dominant_low_peak(sk_band)
    assert abs(peak_theory - FAULT_HZ) / FAULT_HZ < 0.05
    assert abs(peak_sk - FAULT_HZ) / FAULT_HZ < 0.05

    sid = new_session_id()
    e1 = _ev_from_result(sid, theory, "theoretical_reference", peak_theory)
    e2 = _ev_from_result(sid, sk_band, "spectral_kurtosis", peak_sk, sk_best_score=2.1)
    repo = EvidenceRepository(db_session)
    repo.create_many([e1, e2])
    band_results = [
        {"band_label": "theoretical_gmf_mesh_band", "evidence_ids": [e1.evidence_id]},
        {"band_label": "spectral_kurtosis_resonance_band", "evidence_ids": [e2.evidence_id]},
    ]
    agg = AgenticController._aggregate_envelope_multiband_evidence(_Stub(sid, repo), band_results)

    assert agg is not None
    by_ref = {r["reference"]: r for r in agg.observed["stable_matched_references"]}
    assert "planet_local_fault" in by_ref
    assert by_ref["planet_local_fault"]["band_count"] == 2
    assert "consistency_score" not in agg.observed
