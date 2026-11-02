"""阶段 2 单元测试：边带候选生成 ``generate_sideband_candidates``。

主要覆盖：
1. 给定标准齿数 (28/36/100, planet_count=4)，能生成 4 条候选；
2. 候选名字与物理含义对齐（carrier_frequency / sun_relative_to_carrier 等）；
3. 数值与 Willis 解一致（carrier=6.5625, planet_pass=26.25）；
4. 缺失 planet_count 时仍然生成（值为 0），但 reliability 应为 medium。
"""
from __future__ import annotations

import pytest

from dsp.planetary import (
    generate_sideband_candidates,
    solve_simple_planetary,
)
from schemas.gear_schema import GearConfigModel, NominalSpeed


def _config(planet_count: int | None = 4) -> GearConfigModel:
    return GearConfigModel(
        sun_teeth=28,
        planet_teeth=36,
        ring_teeth=100,
        planet_count=planet_count,
        fixed_member="ring",
        input_member="sun",
        output_member="carrier",
        nominal_speed=NominalSpeed(member="sun", value=1800, unit="rpm"),
    )


def test_sideband_candidates_count_and_names() -> None:
    config = _config()
    speeds = solve_simple_planetary(config)
    candidates = generate_sideband_candidates(config, speeds)
    names = {c.name for c in candidates}
    assert names == {
        "carrier_frequency",
        "sun_relative_to_carrier",
        "planet_spin_frequency_abs",
        "planet_pass_frequency",
    }


def test_sideband_candidate_carrier_frequency_value() -> None:
    """carrier_frequency 应为 abs(carrier_speed_hz)≈6.5625。"""
    config = _config()
    speeds = solve_simple_planetary(config)
    candidates = generate_sideband_candidates(config, speeds)
    by_name = {c.name: c.value_hz for c in candidates}
    assert round(by_name["carrier_frequency"], 4) == 6.5625


def test_sideband_candidate_planet_pass_value() -> None:
    """planet_pass_frequency = N_p * abs(f_c) = 4 * 6.5625 = 26.25。"""
    config = _config()
    speeds = solve_simple_planetary(config)
    candidates = generate_sideband_candidates(config, speeds)
    by_name = {c.name: c.value_hz for c in candidates}
    assert round(by_name["planet_pass_frequency"], 4) == 26.25


def test_sideband_candidate_missing_planet_count_returns_zero_planet_pass() -> None:
    """planet_count 缺失时不能假设它，输出 0 而非 NaN，并保持 medium reliability。"""
    config = _config(planet_count=None)
    speeds = solve_simple_planetary(config)
    candidates = generate_sideband_candidates(config, speeds)
    by_name = {c.name: c for c in candidates}
    assert by_name["planet_pass_frequency"].value_hz == 0.0
    assert by_name["planet_pass_frequency"].reliability == "medium"


def test_sideband_candidate_reliability_for_planet_spin_is_medium() -> None:
    """行星轮自转涉及 sun-planet 外啮合方向假设，reliability 标 medium。"""
    config = _config()
    speeds = solve_simple_planetary(config)
    candidates = generate_sideband_candidates(config, speeds)
    by_name = {c.name: c for c in candidates}
    assert by_name["planet_spin_frequency_abs"].reliability == "medium"
