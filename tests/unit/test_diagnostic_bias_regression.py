"""诊断偏差回归测试 (诊断偏差分析与修改规划.md · M1/M2/M3-lite/M7)。

adjudication_basis: mechanism_only
(K1b 协议: 本文件断言均为机制级"方向/相对关系", 不编码任何数据集的"谁对"裁定;
 若未来加入按数据集真值写的断言, 改标 ground_truth 并注明数据集, 无真值时标
 no_ground_truth —— CI (test_adjudication_basis_protocol) 会在真值到达时提示复审。)

锚定本案: 同一信号弱冲击/欠定 (kurtosis≈3) 时, 同源 GMF/carrier 调制证据不应把
``planet_gear_local_fault`` 顶到 ``carrier_modulation_only`` 之上; 只有出现独立定位证据
(阶次域 / TSA) 时, 局部故障才允许胜出。

断言用"方向/相对关系"而非精确分数 (v3 教训: 精确数受 prior/missing/饱和/cap 多重影响)。
"""
from __future__ import annotations

from agents.hypothesis_agent import HypothesisAgent
from blackboard.state_manager import BlackboardStateManager
from core.ids import new_asset_id, new_evidence_id, new_session_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.session_repository import SessionRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.blackboard_schema import BlackboardState
from schemas.evidence_schema import EvidenceObject


def _ev(session_id, evidence_type, method, observed, confidence_hint=0.8) -> EvidenceObject:
    return EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id=session_id,
        evidence_type=evidence_type,
        method=method,
        confidence_hint=confidence_hint,
        observed=observed,
        supports=[],
        does_not_prove=[],
        limitations=[],
        recommended_next_questions=[],
    )


def _envelope(session_id, band, refs, *, confidence_hint=0.75, band_source="theoretical_reference", band_confidence=0.8, sk_best_score=None):
    """refs: [(x_value, matched_reference|None)] 顺序即峰强度降序。"""
    peaks = []
    for i, (xv, ref) in enumerate(refs):
        amp = max(0.1, 2.0 - 0.3 * i)
        peaks.append({"x_value": xv, "amplitude": amp, "prominence": amp, "matched_reference": ref})
    obs = {"band_source": band_source, "band_confidence": band_confidence, "selected_band": band, "top_peaks": peaks}
    if sk_best_score is not None:
        obs["sk_best_score"] = sk_best_score
    return _ev(session_id, "envelope_periodic_impulse", "envelope_spectrum", obs, confidence_hint)


def _setup(db_session, sample_asset_payload, suffix, *, low_impulsive=True):
    asset_id = new_asset_id()
    AssetRepository(db_session).create(asset_id, AssetCreateRequest(**sample_asset_payload))
    sid = new_session_id()
    SessionRepository(db_session).create(
        session_id=sid, asset_id=asset_id, signal_ids=[], user_goal=f"bias_{suffix}", blackboard_initialized=True
    )
    BlackboardStateManager(BlackboardRepository(db_session)).initialize(
        BlackboardState(session_id=sid, asset_id=asset_id, quality_state={})
    )
    evs: list[EvidenceObject] = []
    if low_impulsive:
        evs.append(_ev(sid, "baseline_impulsiveness", "baseline_impulsiveness_check", {"impulsiveness_band": "low", "kurtosis": 3.0}))
    return sid, evs


def _run(db_session, sid, evs):
    EvidenceRepository(db_session).create_many(evs)
    HypothesisAgent(db_session).update_from_new_evidence(sid, [e.evidence_id for e in evs])
    return {h.name: h for h in HypothesisRepository(db_session).list_by_session(sid)}


def test_modulation_only_does_not_localize_planet(db_session, sample_asset_payload):
    """本案核心: 低冲击 + 同源调制证据 (GMF边带/倒谱/峰匹配/包络匹配 carrier·sun, 无 planet_spin)
    时, planet_gear 不得高于 carrier_modulation_only, 且 planet confidence ≤ medium。"""
    sid, evs = _setup(db_session, sample_asset_payload, "modonly")
    evs += [
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {"best_spacing_match": "carrier_frequency"}),
        _ev(sid, "cepstral_sideband_spacing", "cepstrum_analysis", {}),
        _ev(sid, "peak_theory_match", "peak_to_theory_matcher", {}),
        _envelope(sid, [579.0, 965.0], [(60.0, None), (22.7, "sun_relative_to_carrier"), (7.3, "carrier_frequency")]),
    ]
    hyps = _run(db_session, sid, evs)
    planet = hyps["planet_gear_local_fault"].current_score
    carrier = hyps["carrier_modulation_only"].current_score
    assert planet <= carrier + 1e-9, f"planet={planet} 不应超过 carrier={carrier} (同源调制不应定位 planet)"
    assert hyps["planet_gear_local_fault"].confidence_level in {"low", "medium"}


def test_envelope_carrier_peak_supports_carrier_not_planet(db_session, sample_asset_payload):
    """M1: 包络只解出 carrier_frequency 主峰时, 支持 carrier_modulation_only 而非 planet。"""
    sid, evs = _setup(db_session, sample_asset_payload, "envcarrier", low_impulsive=False)
    evs.append(_envelope(sid, [579.0, 965.0], [(7.3, "carrier_frequency")]))
    hyps = _run(db_session, sid, evs)
    assert hyps["carrier_modulation_only"].current_score > hyps["planet_gear_local_fault"].current_score


def test_duplicate_envelope_not_double_counted(db_session, sample_asset_payload):
    """M2: 同带同峰 envelope 重复跑两次, planet 支持不翻倍 (评分去重)。"""
    sid_a, evs_a = _setup(db_session, sample_asset_payload, "dup_a", low_impulsive=False)
    evs_a.append(_envelope(sid_a, [579.0, 965.0], [(14.2, "planet_spin_frequency_abs")]))
    hyps_a = _run(db_session, sid_a, evs_a)

    sid_b, evs_b = _setup(db_session, sample_asset_payload, "dup_b", low_impulsive=False)
    evs_b.append(_envelope(sid_b, [579.0, 965.0], [(14.2, "planet_spin_frequency_abs")]))
    evs_b.append(_envelope(sid_b, [579.0, 965.0], [(14.2, "planet_spin_frequency_abs")]))  # 重复观测
    hyps_b = _run(db_session, sid_b, evs_b)

    assert abs(hyps_a["planet_gear_local_fault"].current_score - hyps_b["planet_gear_local_fault"].current_score) < 1e-6
    assert len(hyps_b["planet_gear_local_fault"].supporting_evidence_ids) == 1


def test_independent_localizer_releases_low_impulsiveness_cap(db_session, sample_asset_payload):
    """M7: 低冲击下若有独立定位证据 (order_envelope / TSA), planet 不被低冲击 cap 锁死。"""
    sid, evs = _setup(db_session, sample_asset_payload, "indep")
    evs += [
        _ev(sid, "order_envelope_periodic_impulse", "order_envelope_spectrum",
            {"top_peaks": [{"x_value": 0.47, "amplitude": 3.0, "prominence": 3.0, "matched_reference": "planet_spin_order"}]}, 0.85),
        _ev(sid, "synchronous_average_structure", "planetary_tsa", {}, 0.8),
    ]
    hyps = _run(db_session, sid, evs)
    assert "m7_low_impulsiveness_cap" not in (hyps["planet_gear_local_fault"].score_breakdown or {})


def test_low_impulsiveness_caps_local_faults_symmetrically(db_session, sample_asset_payload):
    """M7/E6 — P0-3 对称化 (故障诊断分析优化.md, 2026-07-14): 独立信号分析证明旧
    "planet 豁免" 造成系统性偏置 (sun1800 真值 sun 却判 planet)。新语义: 低冲击 +
    仅调制证据时, planet 与 sun 同样走 0.60 cap, 不再有 e6 豁免键; 带内峭度高
    (band_impulsiveness_assessment ≥4.5) 时整个 cap 分支不进入 (见 _has_low_impulsiveness)。"""
    # planet 场景: 低冲击 + 仅调制证据 → 与 sun 同样 cap ≤0.60, 无豁免轨迹
    sid, evs = _setup(db_session, sample_asset_payload, "cap_planet")
    evs += [
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {}),
        _ev(sid, "cepstral_sideband_spacing", "cepstrum_analysis", {}),
        _ev(sid, "peak_theory_match", "peak_to_theory_matcher", {}),
        _envelope(sid, [579.0, 965.0], [(14.2, "planet_spin_frequency_abs")]),
    ]
    hyps = _run(db_session, sid, evs)
    planet = hyps["planet_gear_local_fault"]
    assert "e6_planet_low_kurtosis_exempt" not in (planet.score_breakdown or {})
    assert planet.score_breakdown.get("deterministic_score", 1.0) <= 0.60 + 1e-9
    assert planet.confidence_level in {"low", "medium"}

    # sun 场景 (语义不变): 强 sun 调制证据 + 低冲击 + 无独立定位 → 仍 cap ≤0.60
    sid2, evs2 = _setup(db_session, sample_asset_payload, "cap_sun")
    evs2 += [
        _ev(sid2, "gmf_sideband_pattern", "gmf_sideband_detector", {}),
        _ev(sid2, "cepstral_sideband_spacing", "cepstrum_analysis", {}),
        _ev(sid2, "peak_theory_match", "peak_to_theory_matcher", {}),
        _envelope(sid2, [579.0, 965.0], [(22.7, "sun_relative_to_carrier")]),
        _envelope(sid2, [400.0, 900.0], [(22.7, "sun_relative_to_carrier")]),
    ]
    hyps2 = _run(db_session, sid2, evs2)
    sun = hyps2["sun_gear_local_fault"]
    assert sun.score_breakdown.get("deterministic_score", 1.0) <= 0.60 + 1e-9
    assert sun.confidence_level in {"low", "medium"}


def test_impulsive_band_overrides_global_low_kurtosis(db_session, sample_asset_payload):
    """P0-3: band_impulsiveness_assessment (max_band_kurtosis≥4.5) 在场时, 全局低峭度
    不再触发 M7 cap —— 对应 sun1200 实测 "全局 K=3.03 / 带内 K=7.71" 场景。"""
    sid, evs = _setup(db_session, sample_asset_payload, "band_override")  # 含全局低峭度基线
    evs += [
        _ev(sid, "band_impulsiveness_assessment", "impulsiveness_coverage_check",
            {"max_band_kurtosis": 7.7, "max_band": [6950.0, 7450.0]}),
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {}),
        _ev(sid, "cepstral_sideband_spacing", "cepstrum_analysis", {}),
        _ev(sid, "peak_theory_match", "peak_to_theory_matcher", {}),
        _envelope(sid, [579.0, 965.0], [(22.7, "sun_relative_to_carrier")]),
        _envelope(sid, [400.0, 900.0], [(22.7, "sun_relative_to_carrier")]),
    ]
    hyps = _run(db_session, sid, evs)
    sun = hyps["sun_gear_local_fault"]
    assert "m7_low_impulsiveness_cap" not in (sun.score_breakdown or {}), (
        "带内冲击证据在场时不得用全局低峭度 cap 局部故障"
    )


def _family_envelope(session_id, *, family, refs, band_role="gmf_modulation_band"):
    """构造带 family_summary 的包络证据 (D1/E1 路径)。"""
    peaks = []
    for i, (xv, ref) in enumerate(refs):
        amp = max(0.1, 2.0 - 0.3 * i)
        peaks.append({"x_value": xv, "amplitude": amp, "prominence": amp, "matched_reference": ref, "relative_error": 0.002 if ref else None})
    obs = {
        "band_source": "theoretical_reference",
        "band_confidence": 0.8,
        "band_role": band_role,
        "selected_band": [400.0, 900.0],
        "top_peaks": peaks,
        "family_summary": [family],
    }
    return _ev(session_id, "envelope_periodic_impulse", "envelope_spectrum", obs, 0.8)


def test_planet_family_with_2x_releases_cap_and_ranks_top(db_session, sample_asset_payload):
    """E1/E6 正例 (600rpm ground truth 形态): planet 族 1x/2x/3x 命中且 2x≥1x (双侧啮合特征)
    + 低冲击 → 族定位器生效 (e1_family_localizer), planet 排到 carrier_modulation_only 之上。"""
    sid, evs = _setup(db_session, sample_asset_payload, "planet_family")
    family = {
        "name": "planet_local_fault",
        "spacing_hz": 14.30,
        "harmonics_found": [1, 2, 3],
        "amplitudes": [0.59, 0.62, 0.34],
        "family_completeness": 3,
        "shape": "irregular",
    }
    evs += [
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {"best_spacing_match": "carrier_frequency"}),
        _family_envelope(
            sid,
            family=family,
            refs=[(14.3, "planet_local_fault"), (28.6, "planet_local_fault_2x"), (4.86, "carrier_frequency")],
        ),
    ]
    hyps = _run(db_session, sid, evs)
    planet = hyps["planet_gear_local_fault"]
    carrier = hyps["carrier_modulation_only"]
    assert planet.current_score > carrier.current_score, (
        f"planet={planet.current_score} 应 > carrier={carrier.current_score} (族证据 + E6 豁免)"
    )
    assert "e1_family_localizer" in (planet.score_breakdown or {})
    assert planet.confidence_level in {"low", "medium"}


def test_sun_monotonic_family_routes_to_geometric(db_session, sample_asset_payload):
    """E7 正例 (1200rpm ground truth 教训): (fs−fc) 族 4 谐波单调衰减 = 强 AM 失真谐波
    (几何偏差形态, 非 N_p 冲击) → input_shaft_or_sun_geometric_deviation 应压过 sun 局部故障。"""
    sid, evs = _setup(db_session, sample_asset_payload, "sun_geo")
    family = {
        "name": "sun_relative_to_carrier",
        "spacing_hz": 15.16,
        "harmonics_found": [1, 2, 3, 4],
        "amplitudes": [1.61, 0.72, 0.71, 0.55],
        "family_completeness": 4,
        "shape": "monotonic_decay",
    }
    evs += [
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {"best_spacing_match": "carrier_frequency"}),
        _family_envelope(sid, family=family, refs=[(15.16, "sun_relative_to_carrier")]),
    ]
    hyps = _run(db_session, sid, evs)
    geo = hyps["input_shaft_or_sun_geometric_deviation"]
    sun = hyps["sun_gear_local_fault"]
    assert geo.current_score > sun.current_score, (
        f"geometric={geo.current_score} 应 > sun={sun.current_score} (单调衰减族路由)"
    )


def _member_envelope(session_id, *, ref, rel_err, band_role, x_value=15.158, evidence_type="envelope_periodic_impulse", method="envelope_spectrum"):
    """构造一条"成员特异峰"证据: 主峰精确命中 ref, 携带 relative_error + band_role。"""
    peaks = [
        {"x_value": x_value, "amplitude": 2.0, "prominence": 2.0, "matched_reference": ref, "relative_error": rel_err},
        {"x_value": x_value * 2, "amplitude": 0.3, "prominence": 0.3, "matched_reference": None, "relative_error": None},
    ]
    obs = {
        "band_source": "theoretical_reference",
        "band_confidence": 0.8,
        "band_role": band_role,
        "selected_band": [400.0, 900.0],
        "top_peaks": peaks,
    }
    return _ev(session_id, evidence_type, method, obs, 0.8)


def test_member_peak_on_gmf_band_ranks_sun_above_planet_but_caps_medium(db_session, sample_asset_payload):
    """B1 (5.2): 低冲击下, GMF 带上精确命中 sun_relative_to_carrier 的成员峰, 使 sun 排到 planet 之上
    (绕过 0.45 group cap), 但单条成员峰 confidence 封顶 medium, 且 score_breakdown 记录解 cap 轨迹。"""
    sid, evs = _setup(db_session, sample_asset_payload, "member_sun")
    evs += [
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {"best_spacing_match": "carrier_frequency"}),
        _member_envelope(sid, ref="sun_relative_to_carrier", rel_err=0.001, band_role="gmf_modulation_band"),
    ]
    hyps = _run(db_session, sid, evs)
    sun = hyps["sun_gear_local_fault"]
    planet = hyps["planet_gear_local_fault"]
    assert sun.current_score > planet.current_score, f"sun={sun.current_score} 应 > planet={planet.current_score}"
    assert sun.confidence_level in {"low", "medium"}, "单条成员峰不得给 high"
    assert "b1_member_localizer_uncapped" in (sun.score_breakdown or {})


def test_member_peak_requires_anchored_band_role(db_session, sample_asset_payload):
    """B1 负例: 同样的 sun 成员峰, 但 band_role 未锚定 (None) 时不享受解 cap —— 仍走 0.45 group cap。"""
    sid, evs = _setup(db_session, sample_asset_payload, "member_unanchored")
    evs += [
        _ev(sid, "gmf_sideband_pattern", "gmf_sideband_detector", {}),
        _member_envelope(sid, ref="sun_relative_to_carrier", rel_err=0.001, band_role=None),
    ]
    hyps = _run(db_session, sid, evs)
    assert "b1_member_localizer_uncapped" not in (hyps["sun_gear_local_fault"].score_breakdown or {})


def test_member_peak_requires_gmf_evidence_condition6(db_session, sample_asset_payload):
    """B1 负例: GMF 带成员峰存在, 但 session 内无 gmf_sideband_pattern/peak_theory_match (条件6 不满足)
    时, 不视为独立定位。"""
    sid, evs = _setup(db_session, sample_asset_payload, "member_nogmf")
    evs.append(_member_envelope(sid, ref="sun_relative_to_carrier", rel_err=0.001, band_role="gmf_modulation_band"))
    hyps = _run(db_session, sid, evs)
    assert "b1_member_localizer_uncapped" not in (hyps["sun_gear_local_fault"].score_breakdown or {})


def test_resonance_member_peak_routes_to_sun(db_session, sample_asset_payload):
    """B2 (5.4): resonance_demodulation 的成员峰 (band_role=resonance) 经 mapper 路由到 sun_gear_local_fault,
    且被 B1 识别为独立定位 —— 此前 resonance 对确定性打分不可见 (R5)。"""
    sid, evs = _setup(db_session, sample_asset_payload, "resonance_sun")
    evs += [
        _ev(sid, "peak_theory_match", "peak_to_theory_matcher", {}),
        _member_envelope(
            sid, ref="sun_relative_to_carrier", rel_err=0.001, band_role="resonance",
            evidence_type="resonance_demodulation", method="resonance_demodulation",
        ),
    ]
    hyps = _run(db_session, sid, evs)
    sun = hyps["sun_gear_local_fault"]
    assert sun.current_score > sun.prior, "resonance 成员峰应给 sun 加分 (R5 修复)"
    assert sun.current_score > hyps["planet_gear_local_fault"].current_score
    assert "b1_member_localizer_uncapped" in (sun.score_breakdown or {})
