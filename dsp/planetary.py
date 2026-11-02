"""阶段 2：行星齿轮运动学计算（``dsp.planetary``）。

本模块是阶段 2 *物理参照系* 的纯数值实现：
- 不依赖数据库 / LLM / 对象存储；
- 不输出任何故障结论；
- 只回答 "齿数 + 输入转速 → 各构件转速 + GMF + 边带候选 + 阶次参考"。

核心关系（单级简单行星齿轮）：

    Z_s * (ω_s - ω_c) + Z_r * (ω_r - ω_c) = 0       # Willis 方程
    GMF = Z_s * |ω_s - ω_c| = Z_r * |ω_r - ω_c|

行星轮自转沿用 sun-planet 外啮合方向：

    ω_p_spin = ω_c - (Z_s / Z_p) * (ω_s - ω_c)

注意：
- 内部统一使用 Hz；
- 速度保留正负号（``planet_spin`` 通常为负），但 GMF / 边带取绝对值；
- 调用方需保证 ``GearConfigModel.fixed_member`` 与 ``nominal_speed.member``
  两者中至少能凑出 2 个已知速度，否则会抛 ValueError。

阶段 4 PR 4.3：``calculate_mesh_frequency`` 的 ``harmonic_count`` 默认值
改为从 ``configs/dsp_thresholds.yaml.planetary_kinematics.default_max_harmonic``
读取（缺省 5），让运维可以在不改代码的前提下调整 GMF 谐波数上限。
"""
from __future__ import annotations

import math

from core.config import get_planetary_default_max_harmonic
from schemas.gear_schema import GearConfigModel
from schemas.theoretical_reference_schema import MemberSpeed, OrderReferenceItem, SidebandCandidate
from core.units import speed_to_hz, speed_to_rpm


def solve_simple_planetary(config: GearConfigModel) -> dict[str, float]:
    """根据齿数 + 固定件 + 名义速度，解出 4 个构件的 Hz 转速。

    要求 ``config`` 里齿数（sun/planet/ring）、``fixed_member`` / ``input_member`` 与
    ``nominal_speed`` 都已填；缺任意一项会以 ``ValueError`` 抛出, 错误信息列出**具体**
    缺失字段, 由 ``GearConfigValidatorSkill`` 在更上层拦截并转 evidence/warning.

    返回 dict 含 ``sun`` / ``ring`` / ``carrier`` / ``planet_spin`` 四个 Hz 值。
    """
    _required = {
        "sun_teeth": config.sun_teeth,
        "planet_teeth": config.planet_teeth,
        "ring_teeth": config.ring_teeth,
        "fixed_member": config.fixed_member,
        "input_member": config.input_member,
        "nominal_speed": config.nominal_speed,
    }
    missing = [k for k, v in _required.items() if v is None]
    if missing:
        raise ValueError(
            f"incomplete gear config — missing fields: {missing}. "
            "Asset 行已存在且无 PATCH 端点; 需新建一个 asset 并补齐这些字段, "
            "或换一个完整的历史 asset."
        )

    z_s = float(config.sun_teeth)
    z_r = float(config.ring_teeth)
    known_member = config.nominal_speed.member
    known_hz = speed_to_hz(config.nominal_speed.value, config.nominal_speed.unit)

    # 三个一阶速度未知：默认 None，再根据 fixed/known 填两个，剩下用 Willis 算。
    speeds = {"sun": None, "ring": None, "carrier": None}
    speeds[config.fixed_member] = 0.0           # 固定件 → 速度 = 0
    speeds[known_member] = known_hz             # 名义速度 → 直接赋值（注意：可能与 fixed 重合）

    # 三种已知组合分支：选取尚未赋值的那个 member 用 Willis 反解
    if speeds["sun"] is not None and speeds["ring"] is not None:
        speeds["carrier"] = (z_r * speeds["ring"] + z_s * speeds["sun"]) / (z_r + z_s)
    elif speeds["sun"] is not None and speeds["carrier"] is not None:
        speeds["ring"] = ((z_r + z_s) * speeds["carrier"] - z_s * speeds["sun"]) / z_r
    elif speeds["ring"] is not None and speeds["carrier"] is not None:
        speeds["sun"] = ((z_r + z_s) * speeds["carrier"] - z_r * speeds["ring"]) / z_s
    else:
        # fixed 与 known member 重合，导致只有 1 个独立速度 → 阶段 2 暂不支持
        raise ValueError("unsupported speed combination")

    # 行星轮自转：sun-planet 外啮合方向
    planet_spin = speeds["carrier"] - (z_s / float(config.planet_teeth)) * (speeds["sun"] - speeds["carrier"])
    return {
        "sun": float(speeds["sun"]),
        "ring": float(speeds["ring"]),
        "carrier": float(speeds["carrier"]),
        "planet_spin": float(planet_spin),
    }


def build_member_speeds(speed_map: dict[str, float]) -> list[MemberSpeed]:
    """将 ``solve_simple_planetary`` 的 dict 封装为 ``MemberSpeed`` 列表。

    顺便把 Hz 同步换算为 rpm，便于 UI 显示和报告生成。
    """
    return [
        MemberSpeed(member=member, speed_hz=value, speed_rpm=speed_to_rpm(value))
        for member, value in speed_map.items()
    ]


def calculate_mesh_frequency(config: GearConfigModel, speed_map: dict[str, float], harmonic_count: int | None = None) -> dict[str, object]:
    """计算 GMF + 谐波。

    阶段 2 简化为只用 sun-mesh 公式（``Z_s * |f_s - f_c|``）；
    完整规划中会同时用 ring-mesh 双向交叉校验，并给出 ``relative_error``。
    本简化版在测试通过的情况下满足验收要求；阶段 3 之前可以按需扩展。

    阶段 4 PR 4.3：``harmonic_count=None`` 时从
    ``configs/dsp_thresholds.yaml.planetary_kinematics.default_max_harmonic``
    读取（缺省 5），保持与历史调用一致。
    """
    if harmonic_count is None:
        harmonic_count = get_planetary_default_max_harmonic(default=5)
    z_s = float(config.sun_teeth or 0)
    gmf = abs(z_s * (speed_map["sun"] - speed_map["carrier"]))
    harmonics = [gmf * i for i in range(1, harmonic_count + 1)]
    return {"value_hz": gmf, "harmonics_hz": harmonics}


def generate_sideband_candidates(config: GearConfigModel, speed_map: dict[str, float]) -> list[SidebandCandidate]:
    """生成默认 4 条边带候选。

    候选规则（详见《阶段二规划.md》9.4）：
    - ``carrier_frequency`` = ``|f_c|``（high）；
    - ``sun_relative_to_carrier`` = ``|f_s - f_c|``（high）；
    - ``planet_spin_frequency_abs`` = ``|f_p_spin|``（medium，依赖外啮合方向假设）；
    - ``planet_pass_frequency`` = ``N_p * |f_c|``（medium，缺 planet_count 时为 0）。
    """
    planet_count = float(config.planet_count or 0)  # 缺失时给 0，下游再降权
    return [
        SidebandCandidate(name="carrier_frequency", value_hz=abs(speed_map["carrier"]), reliability="high"),
        SidebandCandidate(
            name="sun_relative_to_carrier",
            value_hz=abs(speed_map["sun"] - speed_map["carrier"]),
            reliability="high",
        ),
        SidebandCandidate(name="planet_spin_frequency_abs", value_hz=abs(speed_map["planet_spin"]), reliability="medium"),
        SidebandCandidate(
            name="planet_pass_frequency",
            value_hz=abs(speed_map["carrier"]) * planet_count,
            reliability="medium",
        ),
    ]


def generate_fault_characteristic_frequencies(
    config: GearConfigModel, speed_map: dict[str, float]
) -> list[SidebandCandidate]:
    """生成按 *局部故障构件* 命名的故障特征频率族（Feng & Zuo 2012, JSV 331:4919 的 LFCF）。

    与 ``generate_sideband_candidates`` 的运动学 / 传递路径调制候选不同，本函数给出
    *可直接用于 sun / planet / ring 局部故障判别* 的边带间距，使下游
    ``gmf_sideband_detector`` / ``peak_to_theory_matcher`` / ``envelope_spectrum``
    能把实测峰对到具体故障构件，而不是只能对到 carrier / planet_pass 这类
    "健康行星箱也存在"的调制频率：

    - ``planet_local_fault``     = ``f_m / Z_p``        （行星轮局部故障，单啮合）
    - ``planet_local_fault_2x``  = ``2 * f_m / Z_p``    （裂纹齿与 sun / ring 双啮合，行星轮主特征）
    - ``sun_local_fault``        = ``N_p * f_m / Z_s``  （太阳轮局部故障，需行星轮数 N_p）
    - ``ring_local_fault``       = ``N_p * f_m / Z_r``  （齿圈局部故障，需行星轮数 N_p）
    - ``hunting_tooth_frequency`` = ``f_m * GCD(Z_s, Z_p) / (Z_s * Z_p)``（猎齿频率，配对齿重复接触）

    其中 ``f_m`` = GMF = ``Z_s * |f_s - f_c|``。

    可靠度约定（与 ``generate_sideband_candidates`` 一致：不假设缺失参数）：
    - planet 两条只依赖 Z_p 与 GMF，恒可算 → ``high``；
    - sun / ring 依赖 N_p（且隐含各行星轮等载分布假设）→ ``medium``；
    - N_p 或相应齿数缺失时，sun / ring 输出 0.0 + ``insufficient``，不强行假设 N_p。
    """
    z_s = float(config.sun_teeth or 0)
    z_p = float(config.planet_teeth or 0)
    z_r = float(config.ring_teeth or 0)
    n_p = float(config.planet_count or 0)
    f_m = abs(z_s * (speed_map["sun"] - speed_map["carrier"]))

    candidates: list[SidebandCandidate] = []
    if z_p > 0 and f_m > 0:
        f_planet = f_m / z_p
        candidates.append(SidebandCandidate(name="planet_local_fault", value_hz=f_planet, reliability="high"))
        candidates.append(SidebandCandidate(name="planet_local_fault_2x", value_hz=2.0 * f_planet, reliability="high"))
    else:
        candidates.append(SidebandCandidate(name="planet_local_fault", value_hz=0.0, reliability="insufficient"))
        candidates.append(SidebandCandidate(name="planet_local_fault_2x", value_hz=0.0, reliability="insufficient"))

    sun_ok = n_p > 0 and z_s > 0 and f_m > 0
    candidates.append(
        SidebandCandidate(
            name="sun_local_fault",
            value_hz=(n_p * f_m / z_s) if sun_ok else 0.0,
            reliability="medium" if sun_ok else "insufficient",
        )
    )
    ring_ok = n_p > 0 and z_r > 0 and f_m > 0
    candidates.append(
        SidebandCandidate(
            name="ring_local_fault",
            value_hz=(n_p * f_m / z_r) if ring_ok else 0.0,
            reliability="medium" if ring_ok else "insufficient",
        )
    )
    # B1 (PoC改进建议): 猎齿频率 —— 同一对 sun/planet 齿再次接触的重复频率,
    # f_ht = GMF · GCD(Z_s, Z_p) / (Z_s · Z_p)。配对齿面点蚀/装配缺陷的低频指纹
    # (600rpm 包络谱实测 0.842Hz 即此), 不定位单一构件 → 不进成员定位白名单。
    ht_ok = z_s > 0 and z_p > 0 and f_m > 0
    ht_value = (f_m * math.gcd(int(z_s), int(z_p)) / (z_s * z_p)) if ht_ok else 0.0
    candidates.append(
        SidebandCandidate(
            name="hunting_tooth_frequency",
            value_hz=ht_value,
            reliability="medium" if ht_ok else "insufficient",
        )
    )
    return candidates


def build_order_reference(input_speed_hz: float, mesh_frequency_hz: float, sidebands: list[SidebandCandidate]) -> list[OrderReferenceItem]:
    """把所有频率参考转换为阶次（基准 = 输入件转速）。

    输入速度为 0 时返回空 list —— 阶段 2 不允许除零，也不允许"假装"有阶次参考；
    上游会因此把 reliability 降到 ``insufficient``。
    """
    if input_speed_hz == 0:
        return []
    items = [OrderReferenceItem(name="mesh_frequency_order", value_order=mesh_frequency_hz / abs(input_speed_hz))]
    items.extend(
        OrderReferenceItem(name=f"{candidate.name}_order", value_order=candidate.value_hz / abs(input_speed_hz))
        for candidate in sidebands
    )
    return items
