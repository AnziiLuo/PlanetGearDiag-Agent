"""单测：P0/P1 判别特征落地（LFCF 故障频率族 / 不对称度+SER / 高阶矩 / 包络路由）。

对应 `故障诊断skill缺口分析.md` §6 P0+P1 的补全：
- dsp.planetary.generate_fault_characteristic_frequencies（sun/planet/ring LFCF + 2x）
- dsp.sidebands.detect_sidebands 的 asymmetry_score / sideband_energy_ratio（附加字段）
- dsp.statistics.higher_order_gear_metrics（真 FM4/M6A/M8A，NA4 无基线返回 None）
- reasoning.evidence_to_hypothesis_mapper._envelope_reference_support 识别 planet_local_fault
"""
from __future__ import annotations

import numpy as np

from dsp.planetary import generate_fault_characteristic_frequencies, generate_sideband_candidates, solve_simple_planetary
from dsp.sidebands import detect_sidebands
from dsp.statistics import higher_order_gear_metrics
from reasoning.evidence_to_hypothesis_mapper import _envelope_reference_support
from schemas.gear_schema import GearConfigModel, NominalSpeed
from schemas.peak_schema import PeakItem


def _config(planet_count: int | None = 4) -> GearConfigModel:
    # 与报告案例同构型: Zs=34, Zp=36, Zr=106, N=4, sun 1200rpm=20Hz
    return GearConfigModel(
        sun_teeth=34, planet_teeth=36, ring_teeth=106, planet_count=planet_count,
        fixed_member="ring", input_member="sun", output_member="carrier",
        nominal_speed=NominalSpeed(member="sun", value=1200, unit="rpm"),
    )


# --------------------------------------------------------------------------- #
# P0.1 LFCF 故障频率族
# --------------------------------------------------------------------------- #
def test_lfcf_values_match_feng_zuo() -> None:
    """sun=N*fm/Zs=60.57, planet=fm/Zp=14.30, 2x=28.60, ring=N*fm/Zr=19.43。"""
    cfg = _config()
    by = {c.name: c.value_hz for c in generate_fault_characteristic_frequencies(cfg, solve_simple_planetary(cfg))}
    assert round(by["planet_local_fault"], 2) == 14.30
    assert round(by["planet_local_fault_2x"], 2) == 28.60
    assert round(by["sun_local_fault"], 2) == 60.57
    assert round(by["ring_local_fault"], 2) == 19.43


def test_lfcf_reliability_and_2x_relation() -> None:
    cfg = _config()
    by = {c.name: c for c in generate_fault_characteristic_frequencies(cfg, solve_simple_planetary(cfg))}
    # planet 仅依赖 Zp/GMF -> high; sun/ring 依赖 N -> medium
    assert by["planet_local_fault"].reliability == "high"
    assert by["sun_local_fault"].reliability == "medium"
    assert by["ring_local_fault"].reliability == "medium"
    assert abs(by["planet_local_fault_2x"].value_hz - 2 * by["planet_local_fault"].value_hz) < 1e-9


def test_lfcf_missing_planet_count_marks_sun_ring_insufficient() -> None:
    """缺 planet_count: sun/ring 无法成立 -> 0.0 + insufficient; planet 仍可算。"""
    cfg = _config(planet_count=None)
    by = {c.name: c for c in generate_fault_characteristic_frequencies(cfg, solve_simple_planetary(cfg))}
    assert by["sun_local_fault"].value_hz == 0.0 and by["sun_local_fault"].reliability == "insufficient"
    assert by["ring_local_fault"].value_hz == 0.0 and by["ring_local_fault"].reliability == "insufficient"
    assert by["planet_local_fault"].reliability == "high"


def test_kinematic_candidate_generator_unchanged() -> None:
    """P0 不得改动原 4 条运动学候选（其精确集合有现存单测约束）。"""
    cfg = _config()
    names = {c.name for c in generate_sideband_candidates(cfg, solve_simple_planetary(cfg))}
    assert names == {"carrier_frequency", "sun_relative_to_carrier", "planet_spin_frequency_abs", "planet_pass_frequency"}


# --------------------------------------------------------------------------- #
# P1.4 不对称度 + SER（附加字段，不改 count/symmetry/combined）
# --------------------------------------------------------------------------- #
def _peak(x: float, amp: float) -> PeakItem:
    return PeakItem(x_value=x, amplitude=amp, prominence=amp, source_skill="test")


def test_detect_sidebands_symmetric_low_asymmetry() -> None:
    peaks = [_peak(100.0, 10.0), _peak(90.0, 2.0), _peak(110.0, 2.0)]
    res = detect_sidebands(peaks, center_hz=100.0, spacing_hz=10.0, tolerance_percent=2.0, max_sideband_order=3)
    assert res["asymmetry_score"] < 1e-6          # 左右等幅 -> 完全对称
    assert round(res["sideband_energy_ratio"], 3) == round((2.0 + 2.0) / 10.0, 3)
    # 向后兼容字段仍在
    assert res["sideband_count"] == 2 and "combined_score" in res


def test_detect_sidebands_one_sided_high_asymmetry() -> None:
    # 仅上边带有显著幅值 -> 强不对称（局部故障特征）
    peaks = [_peak(100.0, 10.0), _peak(90.0, 1.0), _peak(110.0, 9.0)]
    res = detect_sidebands(peaks, center_hz=100.0, spacing_hz=10.0, tolerance_percent=2.0, max_sideband_order=3)
    assert res["asymmetry_score"] > 0.5


# --------------------------------------------------------------------------- #
# P1.5 高阶矩齿轮指标
# --------------------------------------------------------------------------- #
def test_higher_order_metrics_gaussian_baseline() -> None:
    rng = np.random.default_rng(0)
    m = higher_order_gear_metrics(rng.standard_normal(20000))
    assert abs(m["fm4"] - 3.0) < 0.3        # 高斯 -> FM4≈3
    assert m["na4"] is None                  # 无基线方差 -> 不臆造


def test_higher_order_metrics_impulsive_raises_fm4() -> None:
    sig = np.zeros(20000)
    sig[::2000] = 50.0                       # 稀疏强冲击
    m = higher_order_gear_metrics(sig)
    assert m["fm4"] > 5.0 and m["m6a"] > m["fm4"]


def test_higher_order_metrics_na4_with_baseline() -> None:
    sig = np.array([1.0, -1.0, 2.0, -2.0, 0.5])
    m = higher_order_gear_metrics(sig, baseline_variance=1.0)
    assert m["na4"] is not None and m["na4"] > 0


# --------------------------------------------------------------------------- #
# P0.2 包络 matched_reference -> hypothesis 路由
# --------------------------------------------------------------------------- #
def test_envelope_routing_recognizes_planet_lfcf() -> None:
    assert _envelope_reference_support("planet_local_fault") == [("planet_gear_local_fault", 0.55)]
    assert _envelope_reference_support("planet_local_fault_2x") == [("planet_gear_local_fault", 0.55)]


def test_envelope_routing_sun_ring_lfcf() -> None:
    assert _envelope_reference_support("sun_local_fault") == [("sun_gear_local_fault", 0.55)]
    assert _envelope_reference_support("ring_local_fault") == [("ring_gear_local_fault", 0.55)]


def test_envelope_routing_existing_names_unchanged() -> None:
    # 回归: 既有运动学名仍按原规则路由
    assert _envelope_reference_support("planet_spin_frequency_abs") == [
        ("planet_gear_local_fault", 0.55), ("planet_bearing_fault", 0.50)
    ]
    assert _envelope_reference_support("planet_pass_frequency") == [("carrier_modulation_only", 0.50)]
    # 修法五-A4 (评分体系审计 §9.6): fc 间距/族是"路径调制 vs 几何偏差/载荷不均"共同指纹,
    # carrier 独占 0.60 → 加 geo 弱投 0.35 (geo 路由饥饿修复)。
    assert _envelope_reference_support("carrier_frequency") == [
        ("carrier_modulation_only", 0.60),
        ("input_shaft_or_sun_geometric_deviation", 0.35),
    ]


def test_envelope_routing_combination_tones_route_geo() -> None:
    # 修法五-A4: sun_rel ± m×fc 组合音 (调制的再调制) 主投 geo, 弱投 sun —— 不再满额记 sun。
    assert _envelope_reference_support("sun_relative_to_carrier-2*carrier_frequency") == [
        ("input_shaft_or_sun_geometric_deviation", 0.45),
        ("sun_gear_local_fault", 0.30),
    ]
    # 纯 sun_relative_to_carrier (无组合运算符) 仍满额归 sun
    assert _envelope_reference_support("sun_relative_to_carrier") == [("sun_gear_local_fault", 0.55)]
