"""HypothesisAgent。

负责把产出的 EvidenceObject 升级为可推理状态:
1. ``initialize_session``         : 为某 session 初始化候选假设
2. ``update_from_new_evidence``   : 把新 evidence 映射到 hypothesis、写图边、重新评分

设计说明
--------
- 单条 evidence 通过 ``evidence_to_hypothesis_mapper.map_evidence_to_hypotheses``
  映射到 0..N 个假设。该 mapper 在 ``adjust_strength_by_context`` 里实现了规划要求的
  所有上下文折扣 — band_source 不明 ×0.6、tach 质量差 ×0.5、data_quality=poor ×0.6、
  变速场景 PSD/spectrum 类主证据 ×0.5 — 因此 HypothesisAgent 不再需要自己重做这些折扣。
- HypothesisAgent 按 evidence_id 增量替换图边,因此重复调用 update_from_new_evidence
  是幂等的。
- 评分 = prior + Σsupport - Σcontradiction - missing_penalty + consistency_bonus;
- HypothesisAgent 不直接生成 NextDiagnosticQuestion;那一步在
  Orchestrator.update_reasoning_state 中由 next_question_generator 完成。
"""
from __future__ import annotations

import math
from collections import defaultdict

from blackboard.state_manager import BlackboardStateManager
from core.ids import new_hypothesis_id
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.contradiction_repository import ContradictionRepository
from db.repositories.evidence_graph_repository import EvidenceGraphRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from dsp.planetary import (
    generate_fault_characteristic_frequencies,
    generate_sideband_candidates,
    solve_simple_planetary,
)
from reasoning.alternative_cause_generator import generate_alternatives
from reasoning.confidence_calibrator import build_session_coverage, calibrate_confidence
from reasoning.contradiction_detector import detect_contradictions
from reasoning.evidence_consistency_checker import consistency_bonus_for_hypothesis
from reasoning.evidence_graph_update import build_edges_for_evidence
from reasoning.evidence_to_hypothesis_mapper import map_evidence_to_hypotheses
from reasoning.evidence_to_hypothesis_mapper import _envelope_reference_support as _mapper_envelope_reference_support
from reasoning.hypothesis_catalog import normalized_catalog
from reasoning.hypothesis_score_calculator import calculate_support_score, clamp_llm_delta
from reasoning.recommendation_builder import build_next_questions
from schemas.gear_schema import GearConfigModel, NominalSpeed
from schemas.hypothesis_schema import ContradictionRecord, HypothesisInitializeResponse, HypothesisState, HypothesisUpdateResponse


# ---- M2 / M3-lite / M7 评分辅助 ----
# 局部故障假设集 (受 group cap 与低冲击 cap 约束)。
_LOCAL_FAULTS = {
    "sun_gear_local_fault",
    "ring_gear_local_fault",
    "planet_gear_local_fault",
    "planet_bearing_fault",
}
# 同源"调制/边带"现象族: 组内多证据饱和而非线性累加 (M3-lite)。
# 这些证据多在描述同一个 GMF/carrier 调制现象, 不应被当成相互独立证据线性堆叠。
_MODULATION_FAMILY = {
    "gmf_sideband_pattern",
    "cepstral_sideband_spacing",
    "peak_theory_match",
    "envelope_periodic_impulse",
    "squared_envelope_periodic_impulse",
    "harmonic_family_pattern",
    "psd_peak_family",
}
# 独立定位证据 (阶次域 / 同步平均): 出现则解除 M7 低冲击 cap。
_INDEPENDENT_LOCALIZERS = {
    "order_envelope_periodic_impulse",
    "order_domain_peak_family",
    "synchronous_average_structure",
}
_MODULATION_GROUP_CAP = 0.45  # M3-lite: 同源族对局部故障的总支持上限


# B1 (R2): 成员特异峰白名单 —— matched_reference 真实名取自参照生成器。
# carrier_frequency / planet_pass 不作局部齿轮故障定位器 (归"载波调制"现象)。
# 该表是 mapper._envelope_reference_support 的"严格子集": 只收能精确定位到单一局部故障的成员,
# 两边不得独立演化 (见 一致性修改方案 §7-3)。


def _build_member_ref_map() -> dict[str, str]:
    """E8 (PoC改进建议): 白名单从参照生成器输出名**程序化生成**, 禁止手写清单。

    背景: 旧手写表含死键 "planet_spin" (真名 planet_spin_frequency_abs, 精确匹配
    永不命中) 且缺 LFCF 名 (planet_local_fault_2x / sun_local_fault / ring_local_fault),
    结构性偏向 sun —— 错误经 文档→代码 链条固化的实证 (K1)。
    规则:
    - 生成器输出名按前缀归属局部故障假设 (sun_local_fault* / planet_local_fault* /
      ring_local_fault*); ``sun_relative_to_carrier`` 成员指示性保留;
    - B1 派生族名 (``_family_kx``) 继承母参照归属;
    - 非定位参照 (carrier / planet_pass / planet_spin_frequency_abs / hunting_tooth /
      sun_rotation_abs→几何偏差) 不入表。
    一致性由 tests/unit/test_member_ref_map_consistency.py 固化。
    """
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
    generator_names = [
        c.name
        for c in generate_sideband_candidates(config, speed_map)
        + generate_fault_characteristic_frequencies(config, speed_map)
    ]
    prefix_to_hyp = {
        "sun_local_fault": "sun_gear_local_fault",
        "planet_local_fault": "planet_gear_local_fault",
        "ring_local_fault": "ring_gear_local_fault",
        "sun_relative_to_carrier": "sun_gear_local_fault",
    }
    mapping: dict[str, str] = {}
    for name in generator_names:
        for prefix, hyp in prefix_to_hyp.items():
            if name == prefix or name.startswith(prefix + "_"):
                mapping[name] = hyp
                break
    for name, hyp in list(mapping.items()):
        for k in range(2, 6):
            mapping[f"{name}_family_{k}x"] = hyp
    return mapping


_MEMBER_REF_MAP = _build_member_ref_map()
# B1 条件6: session 内须存在 GMF/mesh 证据, 成员峰才视为"独立定位"(否则缺啮合上下文易误判)。
_GMF_EVIDENCE_TYPES = {"gmf_sideband_pattern", "peak_theory_match"}
# B1/D1: 视为"已锚定"的选带角色 (SK/kurtogram 共振带、GMF 理论带、resonance 解调带)。
_ANCHORED_BAND_ROLES = {"impulsive_candidate", "gmf_modulation_band", "resonance"}


def _member_specific_localizer(evidence) -> tuple[str | None, float]:
    """B1: 严格判定某条 envelope/resonance evidence 是否构成"成员特异定位"。

    全部门槛满足才返回 (hypothesis_name, 0.55), 否则 (None, 0.0):
    1. evidence_type ∈ {envelope, squared_envelope, resonance_demodulation};
    2. matched_reference 精确命中成员白名单 (非 substring);
    3. band_role ∈ {gmf_modulation_band, resonance} (低频空带/未锚定带不算);
    4. **绝对判据组合 (修法二.5, 固定覆盖链问题分析 §11)**:
       - 紧公差: relative_error ≤ 0.1% (精修转速后的匹配);
       - 可分辨: 无 ``ambiguous_with`` 竞争标注 (D4);
       - 峰性: prominence > 0 (top_peaks 来自 find_peaks, 局部极大已保证)。
       原判据"prominence ≥ 0.5×最强非 carrier 匹配峰"被移除 —— 成员 LFCF 峰
       (缺陷级现象) 天然弱于 sun_rel/carrier 调制主峰 (传递路径级现象), 相对判据
       在行星箱上永远压制成员峰 (1200rpm 实证: 真 planet 峰 0.634 < 0.5×1.568 被拒,
       虚满族定位器却放行 —— 方向完全反了)。
    (条件"同 session 有 GMF 证据"在调用处统一判定, 不在本函数内。)
    """
    if getattr(evidence, "evidence_type", "") not in {
        "envelope_periodic_impulse",
        "squared_envelope_periodic_impulse",
        "resonance_demodulation",
    }:
        return None, 0.0
    obs = evidence.observed or {}
    band_role = obs.get("band_role")
    if band_role not in {"gmf_modulation_band", "resonance"}:
        return None, 0.0
    peaks = obs.get("top_peaks") or []
    # E7: 同证据的 family_summary 判为单调衰减 (几何偏差形态) 的 sun 系族, 其成员峰的
    # "局部故障"读法已被形态证据降级 —— 这些峰不再触发成员定位器 (交给 mapper 路由几何假设)。
    demoted_refs: set[str] = set()
    for fam in obs.get("family_summary") or []:
        if not isinstance(fam, dict):
            continue
        fam_name = str(fam.get("name") or "")
        if (
            str(fam.get("shape") or "") == "monotonic_decay"
            and "sun" in fam_name.lower()
            and "planet" not in fam_name.lower()
        ):
            demoted_refs.add(fam_name)
    for p in peaks:
        if not isinstance(p, dict):
            continue
        ref_name = p.get("matched_reference") or ""
        if ref_name in demoted_refs:
            continue
        hyp = _MEMBER_REF_MAP.get(ref_name)
        rerr = p.get("relative_error")
        prom = float(p.get("prominence") or p.get("amplitude") or 0)
        if (
            hyp
            and isinstance(rerr, (int, float))
            and rerr <= 0.001
            and prom > 0
            and not p.get("ambiguous_with")
        ):
            return hyp, 0.55
    return None, 0.0


def _family_localizer(evidence) -> tuple[str | None, dict]:
    """E1 (PoC改进建议): 谐波族定位器 —— 族完整性+形态达标时视同独立成员定位。

    与 B1 成员峰同通道生效 (ungrouped 计分 + 解除 M7 低冲击 cap, confidence 仍封 medium)。
    门槛 (修法一.4, 固定覆盖链问题分析 §11: **completeness-only 通道已删除** ——
    该指标曾在 27/27 个族上全域虚满, 是 1200rpm 争议性 high 的直接来源):
    - planet 族: 2x 成员幅值 ≥ 1x (双侧啮合金标准特征) 且 completeness ≥2;
    - 其他成员族: shape == np_enhanced (N_p 次成员增强 = N_p 离散冲击形态) 且 completeness ≥3;
      单调衰减族是强 AM 失真谐波 (几何偏差形态), 不构成局部故障定位 —— 由 mapper 路由到
      input_shaft_or_sun_geometric_deviation。
    """
    if getattr(evidence, "evidence_type", "") not in {
        "envelope_periodic_impulse",
        "squared_envelope_periodic_impulse",
        "resonance_demodulation",
    }:
        return None, {}
    obs = evidence.observed or {}
    if obs.get("band_role") not in _ANCHORED_BAND_ROLES:
        return None, {}
    for fam in obs.get("family_summary") or []:
        if not isinstance(fam, dict):
            continue
        name = str(fam.get("name") or "")
        completeness = int(fam.get("family_completeness") or 0)
        shape = str(fam.get("shape") or "")
        harmonics = list(fam.get("harmonics_found") or [])
        amplitudes = list(fam.get("amplitudes") or [])
        if "planet_local_fault" in name.lower():
            amp_by_k = dict(zip(harmonics, amplitudes))
            two_x_strong = 2 in amp_by_k and 1 in amp_by_k and amp_by_k[2] >= amp_by_k[1]
            if two_x_strong and completeness >= 2:
                return "planet_gear_local_fault", {
                    "family": name,
                    "completeness": completeness,
                    "two_x_strong": two_x_strong,
                }
        elif shape == "np_enhanced" and completeness >= 3:
            routes = _mapper_envelope_reference_support(name)
            if routes and routes[0][0] in _LOCAL_FAULTS:
                return routes[0][0], {"family": name, "completeness": completeness, "shape": shape}
    return None, {}


def _evidence_dedup_key(evidence) -> tuple:
    """M2: 同源证据去重键。

    ``EvidenceObject`` 无 signal_id, 用 session_id; 同 session + 同 type + 同 method +
    同选带 + 同前 3 主峰指纹, 视为重复观测, 评分只计一次 (防同带 envelope 重复跑刷分)。
    """
    obs = evidence.observed or {}
    band = obs.get("selected_band")
    if isinstance(band, (list, tuple)) and len(band) == 2:
        try:
            band_key = (round(float(band[0]), 1), round(float(band[1]), 1))
        except (TypeError, ValueError):
            band_key = None
    else:
        band_key = None
    fp: list[float] = []
    for p in (obs.get("top_peaks") or [])[:3]:
        if isinstance(p, dict) and p.get("x_value") is not None:
            try:
                fp.append(round(float(p["x_value"]), 1))
            except (TypeError, ValueError):
                continue
    return (evidence.session_id, evidence.evidence_type, evidence.method, band_key, tuple(fp))


def _aggregate_support(hyp_name: str, support_edges, evidence_by_id, *, member_localizer_ids=None) -> tuple[float, list[str]]:
    """M2 去重 + M3-lite 同源饱和/group cap, 返回 (support_sum, 去重后的 supporting_ids)。

    B1: ``member_localizer_ids`` 中的 evidence (对本假设构成成员特异定位) 不进调制组,
    按 ungrouped 线性计入, 不受 ``_MODULATION_GROUP_CAP`` 压制 —— 让 GMF 带/resonance 上
    精确命中的成员峰 (如 sun_relative_to_carrier) 能把对应局部故障抬到竞争对手之上。
    """
    member_localizer_ids = member_localizer_ids or set()
    # 1) M2: 按 dedup_key 去重, 同键取贡献最高的一条边
    by_key: dict[tuple, tuple[float, str, str]] = {}
    for edge in support_edges:
        ev = evidence_by_id.get(edge.source_id)
        if ev is None:
            continue
        contrib = calculate_support_score(ev, edge.weight)
        key = _evidence_dedup_key(ev)
        if key not in by_key or contrib > by_key[key][0]:
            by_key[key] = (contrib, edge.source_id, ev.evidence_type)
    kept_ids = [eid for _, eid, _ in by_key.values()]
    # 2) M3-lite: 同源调制族饱和 + 局部故障 group cap; 组外线性累加
    is_local = hyp_name in _LOCAL_FAULTS
    modulation: list[float] = []
    ungrouped = 0.0
    for contrib, _eid, etype in by_key.values():
        if etype in _MODULATION_FAMILY and _eid not in member_localizer_ids:
            modulation.append(contrib)
        else:
            ungrouped += contrib
    grouped_sum = 0.0
    if modulation:
        modulation.sort(reverse=True)
        factors = [1.0, 0.3, 0.15]
        grouped_sum = sum((factors[i] if i < len(factors) else 0.05) * c for i, c in enumerate(modulation))
        if is_local:
            grouped_sum = min(grouped_sum, _MODULATION_GROUP_CAP)
    return ungrouped + grouped_sum, kept_ids


def _domain_of(evidence) -> str | None:
    """D1: evidence → 独立支持域 (order / envelope / tsa / spectral)。

    envelope / resonance 域须来自"锚定带"才计入: band_role∈_ANCHORED_BAND_ROLES 或
    band_confidence≥0.6。未锚定的包络 (随手选的带) 返回 None, 不贡献独立域 —— 避免靠一个
    未锚定包络谱凑够 ">=2 域" 把 confidence 抬到 high。
    """
    et = getattr(evidence, "evidence_type", "") or ""
    if "order" in et:
        return "order"
    if "envelope" in et or et == "resonance_demodulation":
        obs = evidence.observed or {}
        band_role = obs.get("band_role")
        band_conf = obs.get("band_confidence")
        anchored = band_role in _ANCHORED_BAND_ROLES or (
            isinstance(band_conf, (int, float)) and band_conf >= 0.6
        )
        return "envelope" if anchored else None
    if "tsa" in et or "synchronous" in et:
        return "tsa"
    return "spectral"


def _has_low_impulsiveness(all_evidences) -> bool:
    """M7: 是否存在"低冲击"证据 (impulsiveness_band=low / kurtosis≈3)。

    P0-3 (故障诊断分析优化.md): 带内峭度优先于全局峭度 —— 全局 kurtosis 被啮合线
    能量稀释 (实测 sun1200 全局 3.03 vs 带内 7.71)。若存在
    ``band_impulsiveness_assessment`` 证据 (impulsiveness_coverage_check 产出):
    - max_band_kurtosis ≥ 4.5 → 信号存在冲击带, 判 **非低冲击** (覆盖全局判定);
    - max_band_kurtosis ≤ 3.5 → 全频段无冲击, 判低冲击;
    - 介于两者之间 → 回退到全局 baseline 判定。
    """
    band_kurt: float | None = None
    for ev in all_evidences:
        if getattr(ev, "evidence_type", "") == "band_impulsiveness_assessment":
            obs = ev.observed or {}
            k = obs.get("max_band_kurtosis")
            if isinstance(k, (int, float)):
                band_kurt = max(band_kurt, float(k)) if band_kurt is not None else float(k)
    if band_kurt is not None:
        if band_kurt >= 4.5:
            return False
        if band_kurt <= 3.5:
            return True
    for ev in all_evidences:
        if getattr(ev, "evidence_type", "") == "baseline_impulsiveness" or getattr(ev, "method", "") == "baseline_impulsiveness_check":
            obs = ev.observed or {}
            if obs.get("impulsiveness_band") == "low":
                return True
            kurt = obs.get("kurtosis")
            if isinstance(kurt, (int, float)) and kurt < 3.5:
                return True
    return False


def _family_cap_exemption(hyp_name: str, supporting_evidences) -> dict | None:
    """E2 (PoC改进建议): M7 cap 的显式豁免条件。

    ``family_completeness ≥ 3`` 或 N_p× 特征命中 (sun_local_fault / ring_local_fault
    参照匹配) 时不 cap —— 齿面分布式损伤本就不产尖冲击, 完整故障族在场时
    低峭度不构成压分依据。豁免只解分数 cap; confidence 仍封 medium (与 B1 语义一致)。
    E7 例外: 单调衰减的 sun 系族是几何偏差形态, 不豁免局部故障 cap。
    """
    np_refs = {"sun_local_fault", "ring_local_fault"}
    for ev in supporting_evidences:
        if getattr(ev, "evidence_type", "") not in {
            "envelope_periodic_impulse",
            "squared_envelope_periodic_impulse",
            "resonance_demodulation",
        }:
            continue
        obs = ev.observed or {}
        for fam in obs.get("family_summary") or []:
            if not isinstance(fam, dict):
                continue
            name = str(fam.get("name") or "")
            routes = _mapper_envelope_reference_support(name)
            if not routes or routes[0][0] != hyp_name:
                continue
            completeness = int(fam.get("family_completeness") or 0)
            shape = str(fam.get("shape") or "")
            if (
                shape == "monotonic_decay"
                and "sun" in name.lower()
                and "planet" not in name.lower()
            ):
                continue
            if completeness >= 3 or shape == "np_enhanced":
                return {"family": name, "completeness": completeness, "shape": shape}
        for p in obs.get("top_peaks") or []:
            if not isinstance(p, dict):
                continue
            ref = str(p.get("matched_reference") or "")
            if ref in np_refs and _MEMBER_REF_MAP.get(ref) == hyp_name:
                return {"np_peak": ref}
    return None


class HypothesisAgent:
    """假设管理 Agent。"""

    def __init__(self, db):
        self.db = db
        self.hypothesis_repo = HypothesisRepository(db)
        self.evidence_repo = EvidenceRepository(db)
        self.edge_repo = EvidenceGraphRepository(db)
        self.contradiction_repo = ContradictionRepository(db)
        self.blackboard_manager = BlackboardStateManager(BlackboardRepository(db))

    def initialize_session(self, session_id: str) -> HypothesisInitializeResponse:
        """为某 session 初始化候选假设。

        若 session 已有假设记录则直接返回(幂等);否则按
        ``normalized_catalog()`` 创建并写入 ``HypothesisRepository`` 与 blackboard。
        """
        existing = self.hypothesis_repo.list_by_session(session_id)
        if existing:
            return HypothesisInitializeResponse(
                session_id=session_id,
                initialized_count=len(existing),
                hypothesis_ids=[item.hypothesis_id for item in existing],
            )
        created: list[HypothesisState] = []
        for definition in normalized_catalog():
            created.append(
                self.hypothesis_repo.upsert(
                    HypothesisState(
                        hypothesis_id=new_hypothesis_id(),
                        session_id=session_id,
                        name=definition.name,
                        description=definition.description,
                        prior=definition.prior,
                        current_score=definition.prior,
                        confidence_level="low",
                        missing_evidence=definition.default_missing_evidence,
                        alternative_explanations=definition.default_alternatives,
                        assumptions=definition.assumptions,
                        next_best_questions=[],
                        score_breakdown={"prior": definition.prior, "support_sum": 0.0, "contradiction_penalty": 0.0, "missing_penalty": 0.0, "consistency_bonus": 0.0},
                    )
                )
            )
        self.blackboard_manager.update_hypothesis_state(
            session_id=session_id,
            hypothesis_ids=[item.hypothesis_id for item in created],
            ranked_hypothesis_ids=[item.hypothesis_id for item in created],
            contradiction_ids=[],
            alternative_explanations=[],
            hypothesis_summary={"top_hypotheses": [item.name for item in created[:3]]},
        )
        return HypothesisInitializeResponse(session_id=session_id, initialized_count=len(created), hypothesis_ids=[item.hypothesis_id for item in created])

    def update_from_new_evidence(self, session_id: str, evidence_ids: list[str]) -> HypothesisUpdateResponse:
        """根据新增的 evidence 更新假设板。

        步骤:
        1. 必要时初始化假设板。
        2. 把每条 evidence 通过 ``map_evidence_to_hypotheses`` 映射成 supports / contradicts 边。
           ``map_evidence_to_hypotheses`` 在 ``adjust_strength_by_context`` 里实现了上下文折扣
           (band_source 不明 ×0.6、tach 质量差 ×0.5、data_quality=poor ×0.6、
            变速 + PSD/spectrum 类主证据 ×0.5),所以 edge.weight 已经是经折扣的强度。
           调用 ``EvidenceGraphRepository.replace_for_evidence`` 写库(幂等)。
        3. 重新计算每个假设的 score:
              score = clamp01(prior + support - 1.2*refute - missing_penalty + consistency_bonus)
        4. 调用 ``contradiction_detector`` 收集反证,并把高严重度反证的代价
           直接施加到 score(每条 -0.15,上限 -0.30)。
        5. 写入 ``ContradictionRepository`` 与 blackboard.hypothesis_summary。
        """
        if not self.hypothesis_repo.list_by_session(session_id):
            self.initialize_session(session_id)
        blackboard = BlackboardRepository(self.db).get(session_id)
        if blackboard is None:
            raise ValueError(f"blackboard not found: {session_id}")
        all_evidences = self.evidence_repo.list_by_session(session_id)
        evidence_by_id = {item.evidence_id: item for item in all_evidences}
        hypotheses = self.hypothesis_repo.list_by_session(session_id)
        hypothesis_by_name = {item.name: item for item in hypotheses}
        quality_state = blackboard.quality_state or {}

        # ---- 1) 把新 evidence 转换成图边(增量替换) ----
        # 通过 ``map_evidence_to_hypotheses`` 把每条 evidence 映射成"已折扣"的支持/反证关系。
        # mapper 内部应用 band_source / tachometer / data_quality / 变速场景的所有上下文折扣,
        # 所以这里得到的 strength 已经反映了规划要求的所有降权约束。
        support_index: dict[str, list[str]] = defaultdict(list)
        for evidence_id in evidence_ids:
            evidence = evidence_by_id.get(evidence_id)
            if evidence is None:
                continue
            mapping = map_evidence_to_hypotheses(evidence, quality_state=quality_state)
            support_map = {
                evidence.evidence_type: [
                    (item["hypothesis"], float(item["strength"]), item["reason"])
                    for item in mapping.get("supports", [])
                    if float(item["strength"]) > 0
                ]
            }
            contradiction_map = {
                evidence.evidence_type: [
                    (item["hypothesis"], float(item["strength"]), item["reason"])
                    for item in mapping.get("refutes", [])
                    if float(item["strength"]) > 0
                ]
            }
            edges = build_edges_for_evidence(session_id, evidence, hypothesis_by_name, support_map, contradiction_map)
            self.edge_repo.replace_for_evidence(session_id, evidence.evidence_id, edges)
            for edge in edges:
                if edge.relation == "supports":
                    support_index[edge.target_id].append(evidence.evidence_id)

        # ---- 2) 把图边按假设聚合,准备评分 ----
        all_edges = self.edge_repo.list_by_session(session_id)
        support_edges_by_hyp: dict[str, list] = defaultdict(list)
        contradiction_edges_by_hyp: dict[str, list] = defaultdict(list)
        for edge in all_edges:
            if edge.relation == "supports":
                support_edges_by_hyp[edge.target_id].append(edge)
            elif edge.relation == "contradicts":
                contradiction_edges_by_hyp[edge.target_id].append(edge)

        # ---- 3) 逐个假设重新评分 ----
        updated_hypotheses: list[HypothesisState] = []
        contradictions_all: list[ContradictionRecord] = []
        low_impulsiveness = _has_low_impulsiveness(all_evidences)  # M7: 与假设无关, 循环外算一次
        # B1: 预计算成员特异定位 (条件6 须 session 内存在 GMF/mesh 证据; 否则成员峰不享受绕 cap)。
        has_gmf_evidence = any(
            getattr(ev, "evidence_type", "") in _GMF_EVIDENCE_TYPES for ev in all_evidences
        )
        member_localizer_by_eid: dict[str, str] = {}
        family_localizer_by_eid: dict[str, dict] = {}
        if has_gmf_evidence:
            for ev in all_evidences:
                hyp_name, _w = _member_specific_localizer(ev)
                # E1: 谐波族定位器与成员峰同通道 (ungrouped + 解 M7 cap); 两者并存时族轨迹照记。
                fam_hyp, fam_info = _family_localizer(ev)
                chosen = hyp_name or fam_hyp
                if chosen:
                    member_localizer_by_eid[ev.evidence_id] = chosen
                if fam_hyp and fam_hyp == chosen:
                    family_localizer_by_eid[ev.evidence_id] = fam_info
        # D2 (R6): session 级覆盖状态 —— 关键解调带是否覆盖、是否有阶次/TSA 等独立域。
        # 后面按假设补 is_specific_local_fault / member_specific_peak_found 后喂 calibrate_confidence。
        session_coverage = build_session_coverage(all_evidences)
        for hypothesis in hypotheses:
            # B1: 本假设的成员定位 evidence 集合 (绕过 0.45 group cap, 并解除 m7 低冲击 cap)。
            member_ids_for_hyp = {
                eid for eid, hname in member_localizer_by_eid.items() if hname == hypothesis.name
            }
            # M2 去重 + M3-lite 同源调制族饱和/group cap; supporting_ids 同步为去重后的集合。
            support_sum, supporting_ids = _aggregate_support(
                hypothesis.name,
                support_edges_by_hyp[hypothesis.hypothesis_id],
                evidence_by_id,
                member_localizer_ids=member_ids_for_hyp,
            )
            has_member_localizer = bool(member_ids_for_hyp & set(supporting_ids))
            contradicting_ids = [edge.source_id for edge in contradiction_edges_by_hyp[hypothesis.hypothesis_id]]
            supporting_evidences = [evidence_by_id[eid] for eid in supporting_ids if eid in evidence_by_id]
            # 反证使用 1.2 倍权重。
            # E6 对称化 (P0-3): 取消 planet 的 baseline_impulsiveness 全额豁免 ——
            # 冲击性类证据的弱化 (×0.5) 已在 mapper 层对 sun/ring/planet/bearing
            # 对称应用, 聚合层不再有成员特殊路径。
            contradiction_penalty = sum(
                calculate_support_score(evidence_by_id[edge.source_id], edge.weight) * 1.2
                for edge in contradiction_edges_by_hyp[hypothesis.hypothesis_id]
                if edge.source_id in evidence_by_id
            )
            # 缺失证据惩罚(每条 0.05,上限 0.15)
            missing_penalty = min(0.05 * len(hypothesis.missing_evidence), 0.15) if support_sum > 0 else 0.0
            consistency_bonus = consistency_bonus_for_hypothesis(hypothesis.name, supporting_evidences)
            # 注意: 变速 + PSD 主证据 0.5 折扣已在 ``map_evidence_to_hypotheses`` 中应用,
            # 此处不再重复折扣 — 否则会双重打折导致 PSD 主证据的支持被压到 0.25 倍.
            raw_score = hypothesis.prior + support_sum - contradiction_penalty - missing_penalty + consistency_bonus
            # 用饱和函数 1 - exp(-raw) 代替 hard clamp(1.0): support_sum 经常 > 1,
            # 直接 clamp 会把多个候选撞平到 1.0, hero 区分不出 leader. 饱和函数保单调、
            # 值域仍在 [0,1], 但 raw=2/3/5 分别落到 0.86/0.95/0.99 — 排序信息保留.
            score = 1.0 - math.exp(-max(raw_score, 0.0))
            alternatives = list(dict.fromkeys(hypothesis.alternative_explanations + generate_alternatives(hypothesis.name, supporting_evidences)))
            updated = hypothesis.model_copy(deep=True)
            updated.supporting_evidence_ids = supporting_ids
            updated.contradicting_evidence_ids = contradicting_ids
            updated.current_score = score
            updated.alternative_explanations = alternatives[:4]
            # P1: 保留 LLM 调分轨迹 (独立 delta 层, 不混入上面的 raw_score)
            prior_adjustments = list((hypothesis.score_breakdown or {}).get("llm_adjustments") or [])
            updated.score_breakdown = {
                "prior": hypothesis.prior,
                "support_sum": round(support_sum, 4),
                "contradiction_penalty": round(contradiction_penalty, 4),
                "missing_penalty": round(missing_penalty, 4),
                "consistency_bonus": round(consistency_bonus, 4),
                "llm_adjustments": prior_adjustments,
            }
            # 计算独立支持域数(用于 calibrate_confidence)。
            # D1 (R6): envelope/resonance 域只在来自"锚定带"(band_role∈锚定集合 或 band_confidence≥0.6)
            # 时才计入 —— 防"随手选的低频空带"上的包络主峰凑出一个独立支持域、把 confidence 抬到 high。
            support_domains = {d for evidence in supporting_evidences if (d := _domain_of(evidence))}
            # 4) 反证检测 → 直接降低评分(每条 -0.15,上限 -0.30)
            provisional_contradictions = detect_contradictions(
                session_id=session_id,
                hypothesis=updated,
                evidences=all_evidences,
                quality_state=blackboard.quality_state,
                theoretical_reference_summary=blackboard.theoretical_reference_summary,
            )
            deterministic_score = max(0.0, updated.current_score - min(0.15 * len(provisional_contradictions), 0.30))
            # M7: 低冲击 (impulsiveness_band=low / kurtosis≈3) 且仅有调制类证据 (无 order/TSA 等独立定位)
            # 时, 给局部故障的 deterministic_score 封顶 0.60 —— 避免欠定信号上靠累加同源调制证据
            # 高置信定位具体齿面故障。若存在独立定位证据则不 cap。
            # B1: 成员特异峰 (member_ids_for_hyp) 视为弱独立定位 —— 解除 0.60 分数 cap(让被定位
            # 的成员能排到竞争对手之上), 但单条成员峰不足以给 high, 故 confidence 仍封顶 medium。
            m7_capped = False
            member_capped = False
            family_ids_for_hyp = {
                eid for eid in (member_ids_for_hyp & set(family_localizer_by_eid)) if eid in set(supporting_ids)
            }
            if family_ids_for_hyp:
                # E1: 族定位轨迹 (与 b1 成员峰同通道解 cap, 单独留痕便于审计)。
                updated.score_breakdown["e1_family_localizer"] = {
                    "evidence_ids": sorted(family_ids_for_hyp),
                    "families": [family_localizer_by_eid[eid] for eid in sorted(family_ids_for_hyp)],
                }
            if low_impulsiveness and hypothesis.name in _LOCAL_FAULTS:
                # E6 对称化 (P0-3): 取消 planet 专属分支 —— 三类齿轮局部故障 + 轴承
                # 在低冲击下走同一套 cap/豁免逻辑。低冲击判定本身已带内峭度感知
                # (_has_low_impulsiveness): 存在冲击带时整段不进入, sun1200 类
                # "全局 3.03 / 带内 7.71" 不再被错误压分。
                # C3: 无 tach 的 TSA (tach_based=False) 不构成独立定位 —— 标称转速误差
                # 累计数千周期后把冲击平均掉, 其"结构存在"不能用来释放低冲击 cap。
                has_independent = any(
                    e.evidence_type in _INDEPENDENT_LOCALIZERS
                    and not (
                        e.evidence_type == "synchronous_average_structure"
                        and (e.observed or {}).get("tach_based") is False
                    )
                    for e in supporting_evidences
                )
                if not has_independent:
                    e2_exempt = _family_cap_exemption(hypothesis.name, supporting_evidences)
                    if has_member_localizer:
                        # 不压分数(允许排首位), 但置信封顶 medium。
                        member_capped = True
                        updated.score_breakdown["b1_member_localizer_uncapped"] = {
                            "evidence_ids": sorted(member_ids_for_hyp & set(supporting_ids)),
                            "reason": "member-specific peak on GMF/resonance band releases the 0.60 score cap; confidence still capped at medium",
                        }
                    elif e2_exempt is not None:
                        # E2: family_completeness ≥3 或 N_p× 命中 → 显式豁免分数 cap
                        # (齿面分布式损伤本就不产尖冲击); confidence 仍封 medium。
                        member_capped = True
                        updated.score_breakdown["e2_family_completeness_exempt"] = {
                            **e2_exempt,
                            "reason": "complete fault family / N_p-enhanced signature present; low kurtosis must not cap distributed tooth damage",
                        }
                    elif deterministic_score > 0.60:
                        updated.score_breakdown["m7_low_impulsiveness_cap"] = {
                            "from": round(deterministic_score, 4),
                            "to": 0.60,
                            "reason": "low impulsiveness + only modulation-family evidence, no independent localizer",
                        }
                        deterministic_score = 0.60
                        m7_capped = True
            # P1: LLM 调分作为独立、限幅的叠加层 —— 不折进 raw_score (避免 1-exp 语义错位 + 双计).
            # 如果 deterministic evidence 快照已变化, 旧 delta 会衰减,避免早期主观调分长期压过新证据。
            evidence_snapshot = sorted(set(supporting_ids + contradicting_ids))
            llm_delta = clamp_llm_delta(
                prior_adjustments,
                current_evidence_snapshot=evidence_snapshot,
            )
            updated.current_score = min(1.0, max(0.0, deterministic_score + llm_delta))
            updated.score_breakdown["deterministic_score"] = round(deterministic_score, 4)
            updated.score_breakdown["llm_delta"] = round(llm_delta, 4)
            updated.score_breakdown["evidence_snapshot"] = evidence_snapshot
            # D2: 组装本假设的覆盖视图 (会话级 + 该假设是否具体局部故障 / 是否有成员峰), 喂置信度闸。
            coverage_view = dict(session_coverage)
            coverage_view["is_specific_local_fault"] = hypothesis.name in _LOCAL_FAULTS
            coverage_view["member_specific_peak_found"] = has_member_localizer
            # 修法一: 部件级假设的判别状态落结构化字段 —— 报告层/blackboard 据此输出"部件待判"。
            if coverage_view["is_specific_local_fault"]:
                updated.score_breakdown["member_discrimination"] = (
                    "present" if has_member_localizer else "absent"
                )
            updated.confidence_level = calibrate_confidence(
                updated.current_score,
                len(provisional_contradictions),
                len(support_domains),
                coverage=coverage_view,
            )
            # C4 (R4): LLM delta 只能影响排序/排查方向, 不得把 confidence 抬到 high ——
            # high 必须由确定性分 (deterministic_score) 独立支撑。
            if updated.confidence_level == "high" and llm_delta > 0:
                det_conf = calibrate_confidence(
                    deterministic_score,
                    len(provisional_contradictions),
                    len(support_domains),
                    coverage=coverage_view,
                )
                if det_conf != "high":
                    updated.confidence_level = "medium"
            # M7/B1: 被低冲击 cap 或仅靠单成员峰解除 cap 的局部故障, confidence 不得超过 medium
            # (即便 llm_delta 把分数推回 >0.70)。
            if (m7_capped or member_capped) and updated.confidence_level == "high":
                updated.confidence_level = "medium"
            updated.next_best_questions = build_next_questions(updated)
            updated_hypotheses.append(self.hypothesis_repo.upsert(updated))
            contradictions_all.extend(provisional_contradictions)

        # ---- 5) 持久化 contradictions + 更新 blackboard ----
        stored_contradictions = self.contradiction_repo.replace_for_session(session_id, contradictions_all)
        ranked = sorted(updated_hypotheses, key=lambda item: item.current_score, reverse=True)
        top_alternatives: list[str] = []
        for item in ranked[:3]:
            top_alternatives.extend(item.alternative_explanations)
        # 修法一: top 假设为部件级局部故障且缺判别性证据时, 在 blackboard 打 member_undetermined,
        # 报告层据此把顶层结论表述为"局部故障成立, 部件待判"而非部件定名。
        member_undetermined = bool(
            ranked
            and ranked[0].name in _LOCAL_FAULTS
            and (ranked[0].score_breakdown or {}).get("member_discrimination") == "absent"
        )
        self.blackboard_manager.update_hypothesis_state(
            session_id=session_id,
            hypothesis_ids=[item.hypothesis_id for item in updated_hypotheses],
            ranked_hypothesis_ids=[item.hypothesis_id for item in ranked],
            contradiction_ids=[item.contradiction_id for item in stored_contradictions],
            alternative_explanations=list(dict.fromkeys(top_alternatives)),
            hypothesis_summary={
                "top_hypotheses": [
                    {
                        "name": item.name,
                        "score": item.current_score,
                        "confidence_level": item.confidence_level,
                    }
                    for item in ranked[:5]
                ],
                # D2: 会话级覆盖状态, 供报告说明"哪些关键带未覆盖、为何未给 high"。
                "coverage_state": session_coverage,
                # 修法一: 部件判别状态 —— true 时报告顶层结论须写"部件待判"。
                "member_undetermined": member_undetermined,
            },
        )
        return HypothesisUpdateResponse(
            session_id=session_id,
            updated_hypothesis_ids=[item.hypothesis_id for item in updated_hypotheses],
            contradiction_ids=[item.contradiction_id for item in stored_contradictions],
            ranked_hypothesis_ids=[item.hypothesis_id for item in ranked],
        )
