"""修法五.1 (固定覆盖链问题分析 §8): 假设对称性审计。

系统对 {sun, planet, ring} 不应有先天偏好 —— 把特征互换, 支持强度应随之互换。
有物理依据的不对称规则必须在本文件显式登记并断言其确切形状, 让"不对称"成为
显式清单而非隐性累积 (E6 教训: 绝对豁免 + 免检形状 + 绕 cap 三重结构优势无人审查)。

显式登记的物理性不对称 (每条附依据):
- E6: baseline 低峭度对 planet 仅弱反证 (×0.5, 无判别证据时) —— 行星轮公转使
  传递路径时变、冲击被抹平 (600rpm 实物真值行星裂纹, 峭度 2.85)。
- E1 形状闸门按部件物理分化: sun/ring 的判别形态是 np_enhanced (N_p 个行星轮轮流
  敲同一缺陷), planet 的判别形态是 two_x_strong (双侧啮合) —— 门槛不同但各自的
  判别形态拿同一 family_weight (对等)。
"""
from __future__ import annotations

from datetime import datetime

import pytest

from reasoning.evidence_to_hypothesis_mapper import (
    _apply_family_routing,
    map_evidence_to_hypotheses,
)
from schemas.evidence_schema import EvidenceObject, EvidenceSupport


def _envelope_evidence(matched_reference: str, prominence: float = 1.0) -> EvidenceObject:
    return EvidenceObject(
        evidence_id=f"EV_test_{matched_reference}",
        session_id="DS_test",
        evidence_type="envelope_periodic_impulse",
        method="envelope_spectrum",
        confidence_hint=0.8,
        observed={
            "band_source": "fast_kurtogram",
            "band_confidence": 0.9,
            "top_peaks": [
                {
                    "frequency_hz": 10.0,
                    "prominence": prominence,
                    "amplitude": prominence,
                    "matched_reference": matched_reference,
                }
            ],
        },
        supports=[],
        refutes=[],
        created_at=datetime(2026, 7, 11),
    )


def _support_strength(mapping: dict, hypothesis: str) -> float:
    return max(
        (float(s["strength"]) for s in mapping["supports"] if s["hypothesis"] == hypothesis),
        default=0.0,
    )


class TestMemberPeakSymmetry:
    """成员 LFCF 峰互换 → 支持强度互换 (无部件偏好)。"""

    def test_local_fault_peaks_get_equal_support(self):
        cases = {
            "sun_local_fault": "sun_gear_local_fault",
            "planet_local_fault": "planet_gear_local_fault",
            "ring_local_fault": "ring_gear_local_fault",
        }
        strengths = {}
        for ref, hyp in cases.items():
            mapping = map_evidence_to_hypotheses(_envelope_evidence(ref), quality_state={})
            strengths[hyp] = _support_strength(mapping, hyp)
        assert strengths["sun_gear_local_fault"] == pytest.approx(
            strengths["planet_gear_local_fault"]
        )
        assert strengths["sun_gear_local_fault"] == pytest.approx(
            strengths["ring_gear_local_fault"]
        )
        assert strengths["sun_gear_local_fault"] > 0


class TestFamilyShapeGateSymmetry:
    """判别形态各自拿满、非判别形态各自失格 —— 门槛物理分化但待遇对等。"""

    @staticmethod
    def _family(name: str, shape: str, amplitudes: list[float]) -> dict:
        return {
            "name": name,
            "family_completeness": len(amplitudes),
            "shape": shape,
            "harmonics_found": list(range(1, len(amplitudes) + 1)),
            "amplitudes": amplitudes,
        }

    def test_discriminative_shapes_get_equal_family_weight(self):
        # sun 的判别形态: np_enhanced; planet 的判别形态: two_x_strong (2x >= 1x)。
        best_sun: dict[str, float] = {}
        _apply_family_routing(
            best_sun,
            [self._family("sun_local_fault", "np_enhanced", [0.5, 0.3, 0.2, 0.9])],
        )
        best_planet: dict[str, float] = {}
        _apply_family_routing(
            best_planet,
            [self._family("planet_local_fault", "irregular", [0.4, 0.5, 0.2, 0.1])],
        )
        assert best_sun.get("sun_gear_local_fault", 0.0) == pytest.approx(
            best_planet.get("planet_gear_local_fault", 0.0)
        )
        assert best_sun.get("sun_gear_local_fault", 0.0) > 0

    def test_planet_completeness_only_no_longer_full_weight(self):
        """修法二.4 + 修法五-A2 (评分体系审计 §9.6): completeness-only 的 planet 族
        不再自记任何族权重 —— 与 sun 系完全同构: 改道 geo (0.45+0.05/阶, 封顶 0.60),
        planet 仅在有独立峰支持时以 ×0.6 保留 (本例无峰支持 → planet 0)。"""
        best: dict[str, float] = {}
        _apply_family_routing(
            best,
            [self._family("planet_local_fault", "monotonic_decay", [0.6, 0.3, 0.2, 0.1, 0.1])],
        )
        assert best.get("planet_gear_local_fault", 0.0) == pytest.approx(0.0)
        assert best.get("input_shaft_or_sun_geometric_deviation", 0.0) == pytest.approx(0.60)

    def test_monotonic_decay_not_full_for_any_member(self):
        """单调衰减 (几何偏差形态) 对任何部件都不得满额记局部故障。"""
        for name, hyp in [
            ("sun_local_fault", "sun_gear_local_fault"),
            ("planet_local_fault", "planet_gear_local_fault"),
        ]:
            best: dict[str, float] = {}
            _apply_family_routing(
                best, [self._family(name, "monotonic_decay", [0.6, 0.3, 0.2, 0.1, 0.1])]
            )
            full_weight = min(0.55 * (1.0 + 0.15 * 4), 0.88)
            assert best.get(hyp, 0.0) < full_weight, f"{name} monotonic_decay 不应拿满"


class TestExplicitAsymmetryRegistry:
    """E6 对称化后 (P0-3, 故障诊断分析优化.md): 冲击性类证据对**所有**局部故障
    统一 ×0.5 弱反证 —— 旧"planet ×0.5 / sun·ring 全额"的不对称是 sun1800 判成
    planet 的评分根源之一, 已删除。"""

    @staticmethod
    def _baseline_refute(hypothesis: str) -> EvidenceObject:
        return EvidenceObject(
            evidence_id=f"EV_baseline_{hypothesis}",
            session_id="DS_test",
            evidence_type="baseline_impulsiveness",
            method="baseline_impulsiveness_check",
            confidence_hint=0.7,
            observed={"impulsiveness_band": "low", "kurtosis": 3.0},
            supports=[],
            refutes=[EvidenceSupport(hypothesis=hypothesis, support_strength=0.13)],
            created_at=datetime(2026, 7, 11),
        )

    def _refute_strength(self, hypothesis: str) -> float:
        mapping = map_evidence_to_hypotheses(self._baseline_refute(hypothesis), quality_state={})
        return max(
            (float(r["strength"]) for r in mapping["refutes"] if r["hypothesis"] == hypothesis),
            default=0.0,
        )

    def test_impulsiveness_refute_symmetric_for_all_members(self):
        """P0-3: sun/ring/planet/bearing 对冲击性反证一视同仁 (×0.5 弱反证)。"""
        for hyp in (
            "sun_gear_local_fault",
            "ring_gear_local_fault",
            "planet_gear_local_fault",
        ):
            assert self._refute_strength(hyp) == pytest.approx(0.13 * 0.5), hyp

    def test_band_impulsiveness_assessment_same_weakening(self):
        """新 band_impulsiveness_assessment (P0-2) 走同一对称弱化路径。"""
        ev = EvidenceObject(
            evidence_id="EV_band_quiet",
            session_id="DS_test",
            evidence_type="band_impulsiveness_assessment",
            method="impulsiveness_coverage_check",
            confidence_hint=0.7,
            observed={"max_band_kurtosis": 3.1},
            supports=[],
            refutes=[EvidenceSupport(hypothesis="sun_gear_local_fault", support_strength=0.20)],
            created_at=datetime(2026, 7, 14),
        )
        mapping = map_evidence_to_hypotheses(ev, quality_state={})
        strength = max(
            (float(r["strength"]) for r in mapping["refutes"] if r["hypothesis"] == "sun_gear_local_fault"),
            default=0.0,
        )
        assert strength == pytest.approx(0.20 * 0.5)


class TestGmfPerSpacingRouting:
    """修法三.1: gmf_sideband_pattern 按 per_spacing 分流, 判别信息不再被丢弃。"""

    @staticmethod
    def _gmf_evidence(rows: list[dict]) -> EvidenceObject:
        return EvidenceObject(
            evidence_id="EV_gmf_test",
            session_id="DS_test",
            evidence_type="gmf_sideband_pattern",
            method="gmf_sideband_detector",
            confidence_hint=0.7,
            observed={"per_spacing": rows},
            supports=[],
            refutes=[],
            created_at=datetime(2026, 7, 11),
        )

    def test_dominant_spacing_wins(self):
        ev = self._gmf_evidence(
            [
                {"spacing_name": "carrier_frequency", "combined_score": 0.9},
                {"spacing_name": "planet_spin_frequency_abs", "combined_score": 0.6},
                {"spacing_name": "ring_local_fault", "combined_score": 0.4},
            ]
        )
        mapping = map_evidence_to_hypotheses(ev, quality_state={})
        carrier = _support_strength(mapping, "carrier_modulation_only")
        planet = _support_strength(mapping, "planet_gear_local_fault")
        ring = _support_strength(mapping, "ring_gear_local_fault")
        assert carrier > planet > ring > 0

    def test_spacing_swap_swaps_support(self):
        """判别对称性: 主导间距互换 → planet/ring 支持互换。"""
        ev_a = self._gmf_evidence(
            [
                {"spacing_name": "planet_local_fault", "combined_score": 0.9},
                {"spacing_name": "ring_local_fault", "combined_score": 0.45},
            ]
        )
        ev_b = self._gmf_evidence(
            [
                {"spacing_name": "planet_local_fault", "combined_score": 0.45},
                {"spacing_name": "ring_local_fault", "combined_score": 0.9},
            ]
        )
        map_a = map_evidence_to_hypotheses(ev_a, quality_state={})
        map_b = map_evidence_to_hypotheses(ev_b, quality_state={})
        assert _support_strength(map_a, "planet_gear_local_fault") == pytest.approx(
            _support_strength(map_b, "ring_gear_local_fault")
        )
        assert _support_strength(map_a, "ring_gear_local_fault") == pytest.approx(
            _support_strength(map_b, "planet_gear_local_fault")
        )
