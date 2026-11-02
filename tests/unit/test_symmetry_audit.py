"""对称性审计 (修法五.1, 固定覆盖链问题分析 §8) —— 量化评分体系的构件偏置。

问题背景: E1/E6/B1 等规则均以行星故障案例为锚定开发, 验收只测灵敏度 ——
怀疑 planet 被"结构性上调"。本审计从四个层面量化:

  A1. 镜像成员签名: 相同强度的构件特异证据 (two_x / np_enhanced 族 + 特征峰),
      planet/sun/ring 各自拿到的支持权重应相等;
  A2. 形状闸不对称: 同为"单调衰减族 + 特征主峰"的弱签名, planet 与 sun 的入账差;
  A3. 反证不对称: 低峭度 baseline 对 planet (E6 ×0.5) vs sun/ring (×1.0);
  A4. 通用证据路由覆盖: 无构件特异证据时, 各假设从通用证据 (相位违规/carrier 主导
      gmf/理论匹配) 收到的支持总量 —— geo 的"路由饥饿"在此暴露;
  B.  端到端镜像: 内存 DB 走真实 HypothesisAgent 聚合 (含先验/饱和/E6 聚合层),
      对比 score(planet|planet签名) vs score(sun|sun签名) 与中性证据下的静息分差。

已知偏置用 xfail(strict=False) 标记 —— 修复后转 XPASS 可见。
纯函数部分可脱离 pytest 直跑 (scripts 内联调用), 端到端用内存 sqlite, 不碰 stage1.db。
"""
from __future__ import annotations

import json

import pytest

from reasoning.evidence_to_hypothesis_mapper import map_evidence_to_hypotheses
from schemas.evidence_schema import EvidenceObject, EvidenceSupport

MEMBERS = ("planet", "sun", "ring")
HYP = {
    "planet": "planet_gear_local_fault",
    "sun": "sun_gear_local_fault",
    "ring": "ring_gear_local_fault",
    "geo": "input_shaft_or_sun_geometric_deviation",
    "carrier": "carrier_modulation_only",
    "bearing": "planet_bearing_fault",
}

_N = [0]


def _eid() -> str:
    _N[0] += 1
    return f"EV_AUDIT_{_N[0]:04d}"


def _ev(session_id: str, evidence_type: str, method: str, observed: dict,
        supports=None, refutes=None) -> EvidenceObject:
    return EvidenceObject(
        evidence_id=_eid(),
        session_id=session_id,
        evidence_type=evidence_type,
        method=method,
        confidence_hint=0.8,
        observed=observed,
        supports=supports or [],
        refutes=refutes or [],
    )


# ---------------------------------------------------------------------------
# 证据构造器 (镜像对称: 除构件名/指纹形态外逐字段相同)
# ---------------------------------------------------------------------------

def make_member_signature(session_id: str, member: str, *, strong: bool = True) -> EvidenceObject:
    """构件特异包络签名。strong=True 用该构件的判别形态
    (planet: two_x_strong; sun/ring: np_enhanced), False 用弱形态 (monotonic_decay)。"""
    name = f"{member}_local_fault"
    if strong:
        amplitudes = [1.0, 1.2, 0.5, 0.3, 0.2] if member == "planet" else [1.0, 0.8, 0.6, 0.4, 0.3]
        shape = "irregular" if member == "planet" else "np_enhanced"
    else:
        amplitudes = [1.0, 0.6, 0.4, 0.25, 0.15]
        shape = "monotonic_decay"
    observed = {
        "top_peaks": [
            {"x_value": 30.0, "amplitude": 1.0, "prominence": 1.0, "matched_reference": name}
        ],
        "family_summary": [
            {
                "name": name,
                "spacing_hz": 30.0,
                "harmonics_found": [1, 2, 3, 4, 5],
                "amplitudes": amplitudes,
                "family_completeness": 5,
                "shape": shape,
            }
        ],
        # 规避与偏置无关的选带折扣, 保证镜像可比
        "band_source": "fast_kurtogram",
        "band_confidence": 0.8,
        "sk_best_score": 5.0,
        "matched_reference_count": 1,
    }
    return _ev(session_id, "envelope_periodic_impulse", "envelope_spectrum", observed)


def make_generic_set(session_id: str) -> list[EvidenceObject]:
    """中性通用证据集: 无任何构件特异内容 (对应 1200rpm '有异常调制但不可定位' 画像)。"""
    rule_violation = _ev(
        session_id, "phasing_rule_violation", "sideband_rule_checker",
        {"violation_energy_ratio": 0.71, "classified_line_count": 100, "phasing_type": "sequential"},
        # P1-1 后续 (2026-07-14): skill 现路由到专属假设 planet_load_sharing_inequality
        # (强度随违规能量比缩放, 0.71 → 0.60), 不再给四个互斥成员假设等额 0.30。
        supports=[EvidenceSupport(hypothesis="planet_load_sharing_inequality", support_strength=0.60)],
    )
    gmf_carrier_dominant = _ev(
        session_id, "gmf_sideband_pattern", "gmf_sideband_detector",
        {"per_spacing": [
            {"spacing_name": "carrier_frequency", "combined_score": 0.9, "sideband_count": 9},
            {"spacing_name": "planet_spin_frequency_abs", "combined_score": 0.3, "sideband_count": 2},
            {"spacing_name": "sun_relative_to_carrier", "combined_score": 0.2, "sideband_count": 1},
            {"spacing_name": "planet_local_fault", "combined_score": 0.0, "sideband_count": 0},
            {"spacing_name": "sun_local_fault", "combined_score": 0.0, "sideband_count": 0},
        ]},
    )
    peak_match = _ev(
        session_id, "peak_theory_match", "peak_to_theory_matcher",
        {"matched_count": 18, "unique_reference_count": 18,
         "grouped_matches": [
             {"reference": "carrier_frequency", "count": 5},
             {"reference": "sun_relative_to_carrier", "count": 3},
             {"reference": "planet_spin_frequency_abs", "count": 2},
         ]},
    )
    low_kurtosis = _ev(
        session_id, "baseline_impulsiveness", "baseline_impulsiveness_check",
        {"kurtosis": 3.0, "impulsiveness": "low"},
        refutes=[
            EvidenceSupport(hypothesis=HYP["sun"], support_strength=0.13),
            EvidenceSupport(hypothesis=HYP["ring"], support_strength=0.13),
            EvidenceSupport(hypothesis=HYP["planet"], support_strength=0.13),
            EvidenceSupport(hypothesis=HYP["bearing"], support_strength=0.10),
        ],
    )
    return [rule_violation, gmf_carrier_dominant, peak_match, low_kurtosis]


# ---------------------------------------------------------------------------
# 审计核心 (纯函数, pytest 与脚本共用)
# ---------------------------------------------------------------------------

def mapper_support(ev: EvidenceObject, hyp: str) -> float:
    out = map_evidence_to_hypotheses(ev)
    return max((s["strength"] for s in out["supports"] if s["hypothesis"] == hyp), default=0.0)


def mapper_refute(ev: EvidenceObject, hyp: str) -> float:
    out = map_evidence_to_hypotheses(ev)
    return max((r["strength"] for r in out["refutes"] if r["hypothesis"] == hyp), default=0.0)


def tally_generic_support(session_id: str = "S_AUDIT") -> dict[str, float]:
    """A4: 通用证据集下各假设收到的支持总量 (sum of per-evidence max)。"""
    totals: dict[str, float] = {k: 0.0 for k in HYP.values()}
    for ev in make_generic_set(session_id):
        out = map_evidence_to_hypotheses(ev)
        per_hyp: dict[str, float] = {}
        for s in out["supports"]:
            per_hyp[s["hypothesis"]] = max(per_hyp.get(s["hypothesis"], 0.0), s["strength"])
        for h, w in per_hyp.items():
            if h in totals:
                totals[h] += w
    return totals


def run_mapper_audit() -> dict:
    """产出量化报告 dict (脚本/测试共用)。"""
    sid = "S_AUDIT"
    strong = {m: mapper_support(make_member_signature(sid, m, strong=True), HYP[m]) for m in MEMBERS}
    weak = {m: mapper_support(make_member_signature(sid, m, strong=False), HYP[m]) for m in MEMBERS}
    weak_geo_reroute = mapper_support(make_member_signature(sid, "sun", strong=False), HYP["geo"])
    baseline = make_generic_set(sid)[-1]
    refutes = {m: mapper_refute(baseline, HYP[m]) for m in MEMBERS}
    generic = tally_generic_support(sid)
    return {
        "A1_strong_signature_own_support": strong,
        "A2_weak_signature_own_support": weak,
        "A2_weak_sun_rerouted_to_geo": weak_geo_reroute,
        "A3_low_kurtosis_refute": refutes,
        "A4_generic_support_totals": generic,
    }


# ---------------------------------------------------------------------------
# Part A: mapper 层 (无 DB)
# ---------------------------------------------------------------------------

def test_a1_strong_member_signature_symmetric():
    """镜像强签名: 各构件用自己的判别形态时, 入账权重必须相等 (修法二后应 PASS)。"""
    r = run_mapper_audit()["A1_strong_signature_own_support"]
    assert r["planet"] == pytest.approx(r["sun"], abs=1e-9), r
    assert r["planet"] == pytest.approx(r["ring"], abs=1e-9), r


def test_a2_weak_signature_symmetric():
    """镜像弱签名 (monotonic_decay): planet 与 sun 的自支持必须相等。

    修法五-A2 (2026-07-13 落地): planet 衰减族与 sun 系同等改道 geo + 峰支持 ×0.6,
    实测 0.33 == 0.33。此前 planet 0.55 vs sun 0.33 (1.67× 不对称)。"""
    r = run_mapper_audit()
    weak = r["A2_weak_signature_own_support"]
    assert weak["planet"] == pytest.approx(weak["sun"], rel=0.05), (
        f"planet={weak['planet']:.3f} vs sun={weak['sun']:.3f} "
        f"(sun 被改道 geo={r['A2_weak_sun_rerouted_to_geo']:.3f})"
    )


def test_a3_refute_symmetric_after_p03():
    """低峭度反证 (P0-3 对称化, 故障诊断分析优化.md): 三构件统一 ×0.5 弱反证 ——
    固化数值防止未来悄悄回到 ×0 绝对豁免或"planet 独享豁免"的旧不对称。"""
    r = run_mapper_audit()["A3_low_kurtosis_refute"]
    assert r["sun"] == pytest.approx(0.065), "sun 应为弱反证 ×0.5 (对称)"
    assert r["ring"] == pytest.approx(0.065), "ring 应为弱反证 ×0.5 (对称)"
    assert r["planet"] == pytest.approx(0.065), "planet 应为弱反证 ×0.5, 不得回退为 0 (绝对豁免)"


def test_a4_generic_evidence_route_coverage_balanced():
    """中性证据集: 三个构件假设与 geo 收到的支持总量应同量级 (比值 ≥ 0.6)。

    修法五-A4 (2026-07-13 落地): carrier 间距/族弱投 geo 0.35、sun_rel±m·fc 组合音
    主投 geo 0.45、peak_theory_match 补 geo 0.35 —— geo 比值 0.25 → 0.85 实测。"""
    t = run_mapper_audit()["A4_generic_support_totals"]
    ref = max(t[HYP["planet"]], 1e-9)
    for key in ("sun", "geo"):
        ratio = t[HYP[key]] / ref
        assert ratio >= 0.6, f"{key} 通用入账 {t[HYP[key]]:.3f} vs planet {ref:.3f} (ratio {ratio:.2f})"


# ---------------------------------------------------------------------------
# Part B: 端到端 (内存 sqlite, 真实 HypothesisAgent 聚合)
# ---------------------------------------------------------------------------

def _memory_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from db.database import Base
    import db.models  # noqa: F401

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def run_e2e_scenario(evidences_builder) -> dict[str, float]:
    """建内存 session → 初始化假设 → 落证据 → 真实聚合 → 返回 {hyp: score}。"""
    from agents.hypothesis_agent import HypothesisAgent
    from blackboard.blackboard import build_initial_blackboard
    from blackboard.state_manager import BlackboardStateManager
    from db.repositories.blackboard_repository import BlackboardRepository
    from db.repositories.evidence_repository import EvidenceRepository
    from db.repositories.hypothesis_repository import HypothesisRepository
    from db.repositories.session_repository import SessionRepository
    from reasoning.hypothesis_initializer import build_initial_states

    db = _memory_db()
    sid = "DS_SYMMETRY_AUDIT"
    SessionRepository(db).create(
        session_id=sid, asset_id="ASSET_AUDIT", signal_ids=[], user_goal="audit",
        blackboard_initialized=False,
    )
    BlackboardStateManager(BlackboardRepository(db)).initialize(
        build_initial_blackboard(
            session_id=sid, asset_id="ASSET_AUDIT", signal_ids=[], user_goal="audit"
        )
    )
    hrepo = HypothesisRepository(db)
    for st in build_initial_states(sid):
        hrepo.upsert(st)
    evs = evidences_builder(sid)
    created = EvidenceRepository(db).create_many(evs)
    HypothesisAgent(db).update_from_new_evidence(
        session_id=sid, evidence_ids=[e.evidence_id for e in created]
    )
    return {h.name: h.current_score for h in hrepo.list_by_session(sid)}


def run_e2e_audit() -> dict:
    neutral = run_e2e_scenario(make_generic_set)
    planet_sig = run_e2e_scenario(
        lambda sid: make_generic_set(sid) + [make_member_signature(sid, "planet", strong=True)]
    )
    sun_sig = run_e2e_scenario(
        lambda sid: make_generic_set(sid) + [make_member_signature(sid, "sun", strong=True)]
    )
    return {"neutral": neutral, "planet_signature": planet_sig, "sun_signature": sun_sig}


@pytest.mark.xfail(strict=False, reason="已知偏置: 中性证据下 planet 对 sun 静息领先 ~0.04 (A3 反证减半 + A4 路由差) — 修法五待修")
def test_b1_neutral_evidence_resting_gap():
    """中性证据 (无任何构件特异内容): 构件假设间静息分差应 < 0.03 (实测 +0.041)。"""
    scores = run_e2e_audit()["neutral"]
    gap = scores[HYP["planet"]] - max(scores[HYP["sun"]], scores[HYP["geo"]])
    assert abs(gap) < 0.03, f"静息分差 {gap:+.3f}: {json.dumps({k: round(scores[HYP[k]],3) for k in ('planet','sun','geo','carrier')})}"


def test_b2_mirror_signature_rank_swap():
    """镜像签名: planet 签名下 planet 应排第一, sun 签名下 sun 应排第一 (定位能力的底线)。"""
    r = run_e2e_audit()
    ps, ss = r["planet_signature"], r["sun_signature"]
    assert ps[HYP["planet"]] > ps[HYP["sun"]], "planet 签名未使 planet 领先"
    assert ss[HYP["sun"]] > ss[HYP["planet"]], (
        f"sun 签名下 sun({ss[HYP['sun']]:.3f}) 未能超过 planet({ss[HYP['planet']]:.3f}) —— 镜像互换失败"
    )


@pytest.mark.xfail(strict=False, reason="已知偏置: 同强度签名下 planet 的绝对分与领先幅度更大 — 修法五待修")
def test_b3_mirror_signature_margin_symmetric():
    """镜像签名: 两个场景的 '本尊领先幅度' 应相等 (±0.03)。"""
    r = run_e2e_audit()
    margin_p = r["planet_signature"][HYP["planet"]] - r["planet_signature"][HYP["sun"]]
    margin_s = r["sun_signature"][HYP["sun"]] - r["sun_signature"][HYP["planet"]]
    assert margin_p == pytest.approx(margin_s, abs=0.03), (
        f"planet 签名领先 {margin_p:+.3f} vs sun 签名领先 {margin_s:+.3f}"
    )
