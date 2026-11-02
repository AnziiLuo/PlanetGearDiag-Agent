"""E8 一致性测试: `_MEMBER_REF_MAP` 的键必须是参照生成器真实可产出的名字。

背景 (PoC改进建议.md E8): 旧白名单沿用过时清单, 含死键 "planet_spin"
(真名 planet_spin_frequency_abs) 且缺 LFCF 名, 导致成员定位器结构性偏向 sun。
E8 落地后白名单由 ``_build_member_ref_map`` 程序化生成 (LFCF 全集 + B1 派生族名
``_family_kx``); 本测试防止生成规则与 dsp/planetary 生成器再次漂移。
"""
from __future__ import annotations

from agents.hypothesis_agent import _MEMBER_REF_MAP
from dsp.planetary import (
    generate_fault_characteristic_frequencies,
    generate_sideband_candidates,
    solve_simple_planetary,
)
from schemas.gear_schema import GearConfigModel, NominalSpeed


def _generator_names() -> set[str]:
    config = GearConfigModel(
        sun_teeth=34,
        planet_teeth=36,
        ring_teeth=106,
        planet_count=4,
        fixed_member="ring",
        input_member="sun",
        output_member="carrier",
        nominal_speed=NominalSpeed(member="sun", value=600.0, unit="rpm"),
    )
    speed_map = solve_simple_planetary(config)
    candidates = generate_sideband_candidates(config, speed_map) + generate_fault_characteristic_frequencies(config, speed_map)
    return {c.name for c in candidates}


def _producible_names() -> set[str]:
    """生成器名 + B1 派生族名空间 (common._derived_spacing_candidates 的命名规约)。"""
    base = _generator_names() | {"sun_rotation_abs"}
    families = {f"{name}_family_{k}x" for name in base for k in range(2, 6)}
    return base | families


def test_member_ref_map_keys_exist_in_generators():
    producible = _producible_names()
    dead_keys = set(_MEMBER_REF_MAP) - producible
    assert not dead_keys, f"_MEMBER_REF_MAP 死键 (生成器/派生规约不产出): {sorted(dead_keys)}"


def test_member_ref_map_covers_all_lfcf():
    """LFCF 全集 (按构件命名的故障判别频率) 必须都能触发成员定位。"""
    expected = {"sun_local_fault", "planet_local_fault", "planet_local_fault_2x", "ring_local_fault"}
    missing = expected - set(_MEMBER_REF_MAP)
    assert not missing, f"LFCF 缺席成员定位白名单: {sorted(missing)}"


def test_member_ref_map_covers_derived_families():
    """E8+B1: 派生族名 (planet_local_fault_family_3x 等) 继承母参照的成员归属。"""
    assert _MEMBER_REF_MAP.get("planet_local_fault_family_3x") == "planet_gear_local_fault"
    assert _MEMBER_REF_MAP.get("sun_local_fault_family_2x") == "sun_gear_local_fault"


def test_member_ref_map_excludes_non_localizing_references():
    """非定位参照 (carrier / planet_pass / 猎齿 / fs 绝对转频) 不得触发成员定位。"""
    for name in ("carrier_frequency", "planet_pass_frequency", "hunting_tooth_frequency", "sun_rotation_abs", "planet_spin_frequency_abs", "planet_spin"):
        assert name not in _MEMBER_REF_MAP, f"{name} 不应在成员定位白名单"
