"""阶段四：Evidence → Hypothesis 映射器。

把 ``hypothesis_score_calculator.support_rules_for_evidence`` 封装为更高层的
"映射函数",输出 supports / refutes / 上限等信息,便于:
- 测试单条 evidence 的语义是否正确
- 给阶段 5 的 LLM Planner 提供"映射理由"

阶段 4 第一版仍然依赖 ``SUPPORT_MAP``;后续可改成读 EvidenceOntology(YAML)。
"""
from __future__ import annotations

from typing import Any

from reasoning.hypothesis_score_calculator import support_rules_for_evidence
from schemas.evidence_schema import EvidenceObject

# 对具体故障部件支持强度的上限,避免单证据过度定位。
COMPONENT_FAULT_CEILINGS: dict[str, float] = {
    "gmf_sideband_pattern": 0.35,
    "time_domain_impulsiveness": 0.25,
    "psd_peak_family": 0.25,
    "harmonic_family_pattern": 0.25,
}

# 当满足某些上下文时对 strength 做乘法折扣
CONTEXT_DISCOUNTS: dict[str, dict[str, float]] = {
    "envelope_periodic_impulse": {"unknown_band": 0.6, "default_band": 0.7},
    "order_envelope_periodic_impulse": {"poor_tachometer": 0.5},
}


def adjust_strength_by_context(
    *,
    evidence: EvidenceObject,
    base_strength: float,
    quality_state: dict[str, Any] | None,
) -> float:
    """根据上下文(数据质量、变速、带源)调整 evidence 对假设的支持强度。"""

    strength = float(base_strength)
    quality_state = quality_state or {}

    # 1) 包络选带折扣 (含平方包络). P8-3: 选带可信度驱动降权 ——
    #    - band_source 不明 (unknown/default/缺失): 沿用原 0.6/0.7 折扣;
    #    - band_source 明确但 band_confidence 很低 (<0.6: 偏离推荐带的 user band=0.5 /
    #      unsafe default=0.25, 见 band_parameter_builder): ×0.6, 不让"随手选的带"上的包络
    #      主峰满强度支持故障, 须靠 GMF sideband / order / TSA 佐证才升. 阈值取 <0.6 以
    #      放过 kurtogram(0.6)/SK(0.7) 等推荐路径, 只惩罚明显未锚定的选带.
    if evidence.evidence_type in {"envelope_periodic_impulse", "squared_envelope_periodic_impulse"}:
        obs = evidence.observed or {}
        band_source = obs.get("band_source") or "unknown"  # None/缺失 → 保守按 unknown
        band_confidence = obs.get("band_confidence")
        # M4: 选带的谱峭度 best_score 低 (弱冲击带) → envelope 支持降权, 不让噪声带满额计分。
        # 把 P8 第3层"低 SK 降权"从 confidence 扩到 support 权重 (需 provenance 把 sk_best_score
        # 写进 envelope observed, 见 agentic_controller._build_envelope_band_variants)。阈值 3.0 对齐
        # Antoni 零基线 SK (白噪≈0, 强冲击>5; 本案噪声带 best_score≈1.96 应被压低)。
        sk_best = obs.get("sk_best_score")
        if isinstance(sk_best, (int, float)) and sk_best < 3.0:
            strength *= 0.4
        # C1: 退化带 (带宽 < 2×max LFCF) 上的包络支持 ×0.4 —— 高于半带宽的调制该带看不见,
        # 其峰对故障定位的证明力有限; 该带也不得作为"特征缺席"的反证来源。
        if obs.get("band_role") == "degenerate_low_frequency":
            strength *= 0.4
        if band_source in {"unknown", "default"}:
            strength *= CONTEXT_DISCOUNTS["envelope_periodic_impulse"].get(f"{band_source}_band", 0.7)
        elif isinstance(band_confidence, (int, float)) and band_confidence < 0.6:
            strength *= 0.6

    # 2) 阶次包络在 tachometer 质量差时折扣
    if evidence.evidence_type == "order_envelope_periodic_impulse":
        tach_quality = quality_state.get("tachometer_quality")
        if tach_quality in {"poor", "unknown"}:
            strength *= CONTEXT_DISCOUNTS["order_envelope_periodic_impulse"].get("poor_tachometer", 0.5)

    # 3) 数据质量差时全局折扣
    if quality_state.get("data_quality") == "poor":
        strength *= 0.6

    # 4) 变速场景下 PSD/spectrum 主证据降权 — 推荐域是 order, 但 evidence 仍是
    #    平稳域 PSD/spectrum 类时, 频率涂抹会让支持失真, 所以打 0.5 折.
    recommended_domain = quality_state.get("recommended_analysis_domain")
    if isinstance(recommended_domain, list) and "order" in recommended_domain:
        if evidence.evidence_type in {
            "psd_peak_family",
            "harmonic_family_pattern",
            "gmf_sideband_pattern",
        }:
            strength *= 0.5

    return max(0.0, min(1.0, strength))


# M1: 包络周期冲击证据按匹配的理论参考分流到对应假设, 而非无差别满额支持局部故障。
# B2 (R5): resonance_demodulation 在 skill 层归一化 top_peaks 并注解 matched_reference 后, 也走此路由,
# 让共振解调出的成员峰 (sun_relative_to_carrier 等) 对确定性打分可见。
_ENVELOPE_TYPES = {"envelope_periodic_impulse", "squared_envelope_periodic_impulse", "resonance_demodulation"}


def _envelope_reference_support(matched_reference: str) -> list[tuple[str, float]]:
    """matched_reference → [(hypothesis, base_weight)]。

    优先级 planet_spin > planet_local_fault > planet_pass > sun_rotation_abs > 组合音 > sun > ring > carrier
    (``sun_relative_to_carrier`` 含 'carrier' 但应归 sun, 故 sun 先于 carrier 判断;
    ``sun_local_fault`` / ``ring_local_fault`` 含 'sun'/'ring' 自然归位)。
    行星通过/载波频率归"调制"现象 (carrier_modulation_only), 而非局部齿面故障。
    E7: ``sun_rotation_abs`` (太阳轮绝对转频) 是几何偏差 (偏心/跳动/浮动) 的一级指纹,
    主投 input_shaft_or_sun_geometric_deviation, 弱投 sun 局部故障。
    修法五-A4 (评分体系审计 §9.4, geo 路由饥饿 0.25 → 补对称路由):
    - ``sun_relative_to_carrier ± m×carrier_frequency`` 组合音 = 调制的再调制,
      是载荷不均/几何偏差的指纹 (1200rpm 多带交叉验证实证: 组合音 2/2 带稳定复现),
      主投 geo 0.45, 弱投 sun 0.30 (不再满额记 sun 局部故障);
    - carrier 间距/族按文献不可与"几何偏差/载荷不均"区分 (fc 间距 + 1阶强快衰减
      同时是二者指纹), carrier_modulation_only 0.60 之外弱投 geo 0.35。
    """
    ref = (matched_reference or "").strip().lower()
    if not ref:
        return []
    if "planet_spin" in ref:
        return [("planet_gear_local_fault", 0.55), ("planet_bearing_fault", 0.50)]
    # LFCF: 实测峰落在 planet 故障特征频率 (fm/Zp 或 2fm/Zp) 上, 直接判别到行星轮局部故障。
    # 放在 planet_pass 之前, 且名串不含 'planet_pass'/'planet_spin', 不与之冲突。
    if "planet_local_fault" in ref:
        return [("planet_gear_local_fault", 0.55)]
    if "planet_pass" in ref:
        return [("carrier_modulation_only", 0.50)]
    if "sun_rotation_abs" in ref:
        return [("input_shaft_or_sun_geometric_deviation", 0.45), ("sun_gear_local_fault", 0.30)]
    # 修法五-A4: sun_rel ± m×fc 组合音 → geo 主投 (在 plain 'sun' 之前判)
    if "sun_relative" in ref and any(op in ref for op in ("+", "-", "*")):
        return [("input_shaft_or_sun_geometric_deviation", 0.45), ("sun_gear_local_fault", 0.30)]
    if "sun" in ref:
        return [("sun_gear_local_fault", 0.55)]
    if "ring" in ref:
        return [("ring_gear_local_fault", 0.55)]
    if "carrier" in ref:
        # 修法五-A4: fc 间距/族是"路径调制 vs 几何偏差/载荷不均"的共同指纹, geo 弱投
        return [("carrier_modulation_only", 0.60), ("input_shaft_or_sun_geometric_deviation", 0.35)]
    return []


_COMPONENT_FAMILY_HYPS = {"sun_gear_local_fault", "planet_gear_local_fault", "ring_gear_local_fault"}


def _apply_family_routing(best: dict[str, float], family_summary: list) -> list[str]:
    """E1 (PoC改进建议): 谐波族完整性 + 形态判别进入评分。

    - ``np_enhanced`` 族 (N_p 次成员增强 = N_p 离散冲击): 对应成员故障
      w = 0.55×(1+0.15×(n−1)), 上限 0.88 —— 族证据与单峰取 max, 不叠加 (防刷分);
    - sun 系族 ``monotonic_decay`` (强 AM 失真谐波 = 几何偏差形态): 支持
      input_shaft_or_sun_geometric_deviation 0.45, 同时 sun 局部故障单峰支持 ×0.6
      (1200rpm 误标教训: (fs−fc) 族 1.61/0.72/0.71/0.55 单调衰减却被读成 sun 局部故障);
    - planet 族: completeness≥3 或 2x 成员幅值 ≥ 1x (双侧啮合特征) → planet 族加成。

    P1-1 相对幅度因子 (故障诊断分析优化.md, sun1800 回归实证): 形态判据 (two_x_strong /
    np_enhanced) 不看族能量占比时, 幅值仅为主导族 1/20 的次要族 (二次调制/传递路径
    残留) 也能拿 0.88 满额加成反超真故障族。成员族加成统一乘
    rel = 本族最强谐波幅值 / 同 evidence 全部族最强谐波幅值 —— 与 M1 峰路由的
    prominence 因子同构, 对 sun/ring/planet 对称。monotonic_decay 的 geo 改道公式
    (0.45+0.05/阶) 不乘 —— 它本就是"把能量解释走"的方向。
    返回 warnings。
    """
    warnings: list[str] = []
    if not family_summary:
        return warnings
    global_max_amp = 0.0
    for fam in family_summary:
        if isinstance(fam, dict):
            for a in fam.get("amplitudes") or []:
                try:
                    global_max_amp = max(global_max_amp, float(a))
                except (TypeError, ValueError):
                    continue
    for fam in family_summary:
        if not isinstance(fam, dict):
            continue
        name = str(fam.get("name") or "")
        completeness = int(fam.get("family_completeness") or 0)
        shape = str(fam.get("shape") or "")
        harmonics = list(fam.get("harmonics_found") or [])
        amplitudes = list(fam.get("amplitudes") or [])
        if completeness < 2:
            continue
        routes = _envelope_reference_support(name)
        target = routes[0][0] if routes else None
        fam_max_amp = max((float(a) for a in amplitudes), default=0.0)
        rel_amp = fam_max_amp / global_max_amp if global_max_amp > 0 else 1.0
        family_weight = min(0.55 * (1.0 + 0.15 * (completeness - 1)), 0.88) * rel_amp
        is_sun_family = ("sun" in name.lower()) and ("planet" not in name.lower())
        if "planet_local_fault" in name.lower():
            amp_by_k = dict(zip(harmonics, amplitudes))
            two_x_strong = 2 in amp_by_k and 1 in amp_by_k and amp_by_k[2] >= amp_by_k[1]
            # 修法二.4 (固定覆盖链问题分析 §11): planet 的判别形态是 two_x_strong (双侧啮合特征)。
            if two_x_strong and completeness >= 2:
                if family_weight > best.get("planet_gear_local_fault", 0.0):
                    best["planet_gear_local_fault"] = family_weight
                    warnings.append(
                        f"E1: planet 族加成 (completeness={completeness}, 2x_strong=True, rel_amp={rel_amp:.2f})"
                    )
            elif completeness >= 3:
                # 修法五-A2 (评分体系审计 §9.4): 无 two_x_strong 的衰减形 planet 族与 sun 系
                # 同等对待 —— 改道几何偏差 (同公式 0.45+0.05/阶, 封顶 0.60), planet 峰支持 ×0.6。
                # 旧行为 (族权重减半仍记 planet 自身) 造成 A2 镜像不对称 0.55 vs 0.33 (实测)。
                geo = min(0.45 + 0.05 * max(completeness - 2, 0), 0.60)
                if geo > best.get("input_shaft_or_sun_geometric_deviation", 0.0):
                    best["input_shaft_or_sun_geometric_deviation"] = geo
                if best.get("planet_gear_local_fault", 0.0) > 0:
                    best["planet_gear_local_fault"] *= 0.6
                warnings.append(
                    f"修法五-A2: planet 族无 two_x_strong (shape={shape}) → 几何偏差改道; planet 峰支持 ×0.6 (completeness={completeness})"
                )
        elif "sun_rotation_abs" in name.lower():
            # E7: fs 及其倍频族是几何偏差 (偏心/跳动/浮动太阳轮) 的一级指纹 ——
            # 1672rpm 阵列证据: fs 成分全局相干 1.00 / 空间 0 阶 / 无 LFCF 边带。
            # 主投几何偏差 (族权重公式), 弱投 sun 局部 (0.30, 与单峰路由一致)。
            if family_weight > best.get("input_shaft_or_sun_geometric_deviation", 0.0):
                best["input_shaft_or_sun_geometric_deviation"] = family_weight
                warnings.append(
                    f"E7: fs 倍频族 → input_shaft_or_sun_geometric_deviation (completeness={completeness}, shape={shape})"
                )
            best["sun_gear_local_fault"] = max(best.get("sun_gear_local_fault", 0.0), 0.30)
        elif shape == "np_enhanced" and target in _COMPONENT_FAMILY_HYPS:
            if family_weight > best.get(target, 0.0):
                best[target] = family_weight
                warnings.append(f"E1: {name} np_enhanced 族加成 → {target} (completeness={completeness})")
        elif shape == "monotonic_decay" and is_sun_family:
            # 完整度越高的单调衰减族, 几何偏差解释越强 (0.45 起步, 每多一阶 +0.05, 封顶 0.60)。
            geo = min(0.45 + 0.05 * max(completeness - 2, 0), 0.60)
            if geo > best.get("input_shaft_or_sun_geometric_deviation", 0.0):
                best["input_shaft_or_sun_geometric_deviation"] = geo
            if best.get("sun_gear_local_fault", 0.0) > 0:
                best["sun_gear_local_fault"] *= 0.6
                warnings.append(f"E7: {name} 单调衰减族 → 几何偏差; sun 局部支持 ×0.6")
    # E2 对称约束: ≥2 个非 carrier 族 (completeness≥2) 时, "only" 假设应失分 (0.60→0.45 等效 ×0.75)。
    # planet_pass (= N·fc) 本质是 carrier 系调制, 不算非 carrier 族。
    non_carrier_families = sum(
        1
        for fam in family_summary
        if isinstance(fam, dict)
        and int(fam.get("family_completeness") or 0) >= 2
        and "carrier" not in str(fam.get("name") or "").lower()
        and "planet_pass" not in str(fam.get("name") or "").lower()
    )
    if non_carrier_families >= 2 and best.get("carrier_modulation_only", 0.0) > 0:
        best["carrier_modulation_only"] *= 0.75
        warnings.append(f"E2: {non_carrier_families} 个非 carrier 族存在, carrier_modulation_only 支持 ×0.75")
    return warnings


def _map_envelope_by_matched_peaks(
    evidence: EvidenceObject,
    *,
    quality_state: dict[str, Any] | None,
) -> dict[str, Any]:
    """M1: 包络周期冲击证据按 ``observed.top_peaks`` 的 matched_reference 分流支持对象。

    - 未匹配理论参考的峰 (含未匹配的第一主峰) **不给任何具体局部故障加分**;
    - 每个 hypothesis 权重 = base[family] × (该 family 最强匹配峰 prominence / 所有匹配峰最大 prominence),
      同一 hypothesis 多峰取最大贡献 (不累加, 避免 family 内刷分);
    - 再经 ``adjust_strength_by_context`` 应用 band_source / band_confidence / SK 等折扣。
    """
    obs = evidence.observed or {}
    peaks = obs.get("top_peaks") or []
    matched: list[tuple[str, float]] = []
    for p in peaks:
        if not isinstance(p, dict):
            continue
        ref = (p.get("matched_reference") or "").strip()
        if not ref:
            continue
        prom = p.get("prominence")
        if prom is None:
            prom = p.get("amplitude")
        try:
            prom = float(prom)
        except (TypeError, ValueError):
            prom = 0.0
        matched.append((ref, max(prom, 0.0)))

    supports: list[dict[str, Any]] = []
    refutes: list[dict[str, Any]] = []
    warnings: list[str] = []
    if not matched:
        warnings.append(
            f"{evidence.evidence_type}: top_peaks 无匹配理论参考, 仅记为 envelope activity, 不支持任何具体故障 (M1)"
        )
        best: dict[str, float] = {}
    else:
        max_prom = max(prom for _, prom in matched) or 1.0
        best = {}
        for ref, prom in matched:
            prom_factor = prom / max_prom if max_prom > 0 else 0.0
            for hyp, base in _envelope_reference_support(ref):
                w = base * prom_factor
                if w > best.get(hyp, 0.0):
                    best[hyp] = w
    # E1/E7/E2: 谐波族完整性 + 形态判别 (family_summary 由 envelope_spectrum D1 产出)。
    warnings.extend(_apply_family_routing(best, obs.get("family_summary") or []))
    for hyp, w in best.items():
        adjusted = adjust_strength_by_context(
            evidence=evidence, base_strength=w, quality_state=quality_state
        )
        supports.append(
            {
                "hypothesis": hyp,
                "strength": adjusted,
                "reason": "M1/E1: envelope 峰按 matched_reference 分流 + 族形态路由 (未匹配峰不计入具体故障)",
            }
        )
    # 合并 evidence 自带 supports / refutes (与通用路径一致)
    for raw in evidence.supports:
        supports.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached supports entry"}
        )
    for raw in evidence.refutes:
        refutes.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached refutes entry"}
        )
    return {"supports": supports, "refutes": refutes, "warnings": warnings}


def _carrier_only_multifamily_discount(evidence: EvidenceObject) -> float:
    """E2 延伸: gmf_sideband_pattern / peak_theory_match 对 carrier_modulation_only 的
    静态满额支持, 在证据自身显示多个非 carrier 参照族命中时 ×0.75。

    与包络路径的 E2 约束同理 —— "only" 假设在多族证据面前应当失分; 此前静态
    ontology 路由绕过了这一约束 (1200rpm 实证: gmf 0.6 + match 0.5 无差别撑 carrier)。
    """
    obs = evidence.observed or {}

    def _is_carrier_system(name: str) -> bool:
        n = name.lower()
        return ("carrier" in n or "planet_pass" in n) and "sun" not in n

    non_carrier = 0
    if evidence.evidence_type == "peak_theory_match":
        for g in obs.get("grouped_matches") or []:
            if isinstance(g, dict):
                ref = str(g.get("reference") or "")
                if ref and not _is_carrier_system(ref) and int(g.get("count") or 0) >= 1:
                    non_carrier += 1
    elif evidence.evidence_type == "gmf_sideband_pattern":
        rows = obs.get("per_spacing") or []
        best = max(
            (float(r.get("combined_score") or 0.0) for r in rows if isinstance(r, dict)),
            default=0.0,
        )
        for r in rows:
            if not isinstance(r, dict):
                continue
            name = str(r.get("spacing_name") or "")
            score = float(r.get("combined_score") or 0.0)
            if name and not _is_carrier_system(name) and best > 0 and score >= 0.5 * best:
                non_carrier += 1
    return 0.75 if non_carrier >= 2 else 1.0


def _map_gmf_sideband_by_spacing(
    evidence: EvidenceObject,
    *,
    quality_state: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """修法三.1 (固定覆盖链问题分析 §5.3): gmf_sideband_pattern 按 per_spacing 判别结果分流。

    detector 已算出各间距的 combined_score (carrier 0.90 vs planet_spin 0.60 这类判别信息),
    但原静态类型级路由把它整个丢弃 —— 两个 observed 天差地别的 session 得到逐位相同的
    planet/geo 分数 (实证)。本函数与 M1 的 matched_reference 分流同构:
    - 每个 spacing 按 ``_envelope_reference_support`` 归属假设, 权重 = base × (score/best);
    - 同一假设多 spacing 取最大贡献 (不累加);
    - 仍受 ``COMPONENT_FAULT_CEILINGS``、上下文折扣约束。
    无 per_spacing 数据时返回 None (回落静态路径)。
    """
    obs = evidence.observed or {}
    rows = [r for r in (obs.get("per_spacing") or []) if isinstance(r, dict)]
    scored = [
        (str(r.get("spacing_name") or ""), float(r.get("combined_score") or 0.0))
        for r in rows
        if r.get("spacing_name")
    ]
    scored = [(name, score) for name, score in scored if score > 0]
    if not scored:
        return None
    best_score = max(score for _, score in scored)
    if best_score <= 0:
        return None
    best: dict[str, float] = {}
    for name, score in scored:
        factor = score / best_score
        for hyp, base in _envelope_reference_support(name):
            w = base * factor
            if w > best.get(hyp, 0.0):
                best[hyp] = w
    supports: list[dict[str, Any]] = []
    refutes: list[dict[str, Any]] = []
    warnings: list[str] = []
    for hyp, w in best.items():
        adjusted = adjust_strength_by_context(
            evidence=evidence, base_strength=w, quality_state=quality_state
        )
        ceiling = COMPONENT_FAULT_CEILINGS.get("gmf_sideband_pattern")
        if ceiling is not None and hyp in {
            "sun_gear_local_fault",
            "ring_gear_local_fault",
            "planet_gear_local_fault",
            "planet_bearing_fault",
        }:
            adjusted = min(adjusted, ceiling)
        supports.append(
            {
                "hypothesis": hyp,
                "strength": adjusted,
                "reason": "修法三: gmf per_spacing 判别分流 (主导间距归属决定支持对象)",
            }
        )
    for raw in evidence.supports:
        supports.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached supports entry"}
        )
    for raw in evidence.refutes:
        refutes.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached refutes entry"}
        )
    return {"supports": supports, "refutes": refutes, "warnings": warnings}


def _map_peak_theory_by_groups(
    evidence: EvidenceObject,
    *,
    quality_state: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """P1-1 (故障诊断分析优化.md): peak_theory_match 按 grouped_matches 参照归属分流。

    旧静态 ontology 路由给 sun/ring/planet 各 0.70 —— 只要有任何匹配 (哪怕全是
    GMF_lx 中心线) 三个互斥成员就同额得分, 是 planet 偏置与分数密集堆叠的来源之一。
    新规则与 M1/修法三同构:
    - ``mesh_center`` 类参照 (GMF_lx): 正常啮合线, 不支持任何成员定位;
    - ``sideband_candidate`` / LFCF 类参照: 经 ``_envelope_reference_support`` 按
      成员唯一线归属, 权重 = base × (幅值/最强匹配幅值), 同假设取最大不累加;
    - 无 grouped_matches 数据时返回 None (回落静态路径, 兼容旧证据回放)。
    """
    obs = evidence.observed or {}
    groups = [g for g in (obs.get("grouped_matches") or []) if isinstance(g, dict)]
    if not groups:
        return None
    routed: list[tuple[str, float]] = []
    for g in groups:
        ref = str(g.get("reference") or "")
        kind = str(g.get("reference_kind") or "")
        if not ref or kind == "mesh_center" or ref.lower().startswith("gmf"):
            continue  # GMF 中心线不定位成员
        try:
            amp = float(g.get("max_amplitude") or 0.0)
        except (TypeError, ValueError):
            amp = 0.0
        routed.append((ref, max(amp, 0.0)))
    supports: list[dict[str, Any]] = []
    refutes: list[dict[str, Any]] = []
    warnings: list[str] = []
    best: dict[str, float] = {}
    if routed:
        max_amp = max(a for _, a in routed) or 1.0
        for ref, amp in routed:
            factor = amp / max_amp if max_amp > 0 else 0.0
            for hyp, base in _envelope_reference_support(ref):
                w = base * factor
                if w > best.get(hyp, 0.0):
                    best[hyp] = w
    else:
        warnings.append(
            "peak_theory_match: 仅 GMF 中心线匹配, 无成员唯一线 —— 不支持任何具体故障 (P1-1)"
        )
    for hyp, w in best.items():
        adjusted = adjust_strength_by_context(
            evidence=evidence, base_strength=w, quality_state=quality_state
        )
        supports.append(
            {
                "hypothesis": hyp,
                "strength": adjusted,
                "reason": "P1-1: peak_theory_match 按 grouped_matches 参照归属分流 (GMF 中心线不定位成员)",
            }
        )
    for raw in evidence.supports:
        supports.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached supports entry"}
        )
    for raw in evidence.refutes:
        refutes.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached refutes entry"}
        )
    return {"supports": supports, "refutes": refutes, "warnings": warnings}


def _map_cepstral_by_matched_spacing(
    evidence: EvidenceObject,
    *,
    quality_state: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """P1-1: cepstral_sideband_spacing 按 matched_spacings 参照归属分流。

    旧静态路由给 sun/ring/planet 各 0.65 无差别支持 —— 倒谱只给"间距"不给"故障件"
    (skill 自己的 does_not_prove 就写着 fault_location)。cepstrum_analysis 现把
    1/quefrency 对照理论边带候选写入 ``matched_spacings``; 无该数据时返回 None
    (回落静态路径, 静态权重已在 ontology 中降为非定位性)。
    """
    obs = evidence.observed or {}
    matched = [m for m in (obs.get("matched_spacings") or []) if isinstance(m, dict)]
    if not matched:
        return None
    best: dict[str, float] = {}
    max_amp = max((float(m.get("amplitude") or 0.0) for m in matched), default=0.0) or 1.0
    for m in matched:
        ref = str(m.get("reference") or "")
        if not ref:
            continue
        factor = max(float(m.get("amplitude") or 0.0), 0.0) / max_amp
        for hyp, base in _envelope_reference_support(ref):
            w = base * factor
            if w > best.get(hyp, 0.0):
                best[hyp] = w
    supports: list[dict[str, Any]] = []
    refutes: list[dict[str, Any]] = []
    for hyp, w in best.items():
        adjusted = adjust_strength_by_context(
            evidence=evidence, base_strength=w, quality_state=quality_state
        )
        supports.append(
            {
                "hypothesis": hyp,
                "strength": adjusted,
                "reason": "P1-1: cepstral 间距按 matched_spacings 参照归属分流",
            }
        )
    for raw in evidence.supports:
        supports.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached supports entry"}
        )
    for raw in evidence.refutes:
        refutes.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached refutes entry"}
        )
    return {"supports": supports, "refutes": refutes, "warnings": []}


def _map_planetary_tsa_dispersion(
    evidence: EvidenceObject,
    *,
    quality_state: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """P1-1 后续 (2026-07-14): planetary_tsa 各行星 RMS 离散度 → 载荷分配不均第二支持域。

    各行星相位同步平均的 RMS 变异系数 (CV=std/mean) 直接度量行星间载荷/传递差异:
    CV ≥ 0.25 → supports planet_load_sharing_inequality, 强度随 CV 线性缩放
    (0.25→0.30, ≥0.60→0.55)。repeatability_score < 0.2 时 TSA 本身不可靠, 不路由。
    与 phasing_rule_violation (频域指纹) 构成两个独立支持域。
    """
    obs = evidence.observed or {}
    if str(obs.get("status") or "") != "computed":
        return None
    try:
        repeatability = float(obs.get("repeatability_score") or 0.0)
    except (TypeError, ValueError):
        repeatability = 0.0
    rms = [float(x) for x in (obs.get("planet_rms") or []) if isinstance(x, (int, float))]
    supports: list[dict[str, Any]] = []
    refutes: list[dict[str, Any]] = []
    warnings: list[str] = []
    if repeatability >= 0.2 and len(rms) >= 2:
        mean = sum(rms) / len(rms)
        if mean > 0:
            var = sum((x - mean) ** 2 for x in rms) / len(rms)
            cv = (var ** 0.5) / mean
            if cv >= 0.25:
                strength = 0.30 + max(0.0, min(1.0, (cv - 0.25) / 0.35)) * 0.25
                adjusted = adjust_strength_by_context(
                    evidence=evidence, base_strength=strength, quality_state=quality_state
                )
                supports.append(
                    {
                        "hypothesis": "planet_load_sharing_inequality",
                        "strength": adjusted,
                        "reason": f"per-planet TSA RMS 离散度 CV={cv:.2f} ≥ 0.25 → 载荷分配不均第二支持域",
                    }
                )
    for raw in evidence.supports:
        supports.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached supports entry"}
        )
    for raw in evidence.refutes:
        refutes.append(
            {"hypothesis": raw.hypothesis, "strength": float(raw.support_strength), "reason": "evidence-attached refutes entry"}
        )
    return {"supports": supports, "refutes": refutes, "warnings": warnings}


def map_evidence_to_hypotheses(
    evidence: EvidenceObject,
    *,
    quality_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """把单条 evidence 映射为对各假设的支持/反驳关系列表。

    返回结构:
    ```
    {
      "supports": [{"hypothesis": "...", "strength": 0.6, "reason": "..."}],
      "refutes":  [{"hypothesis": "...", "strength": 0.4, "reason": "..."}],
      "warnings": ["..."]
    }
    ```
    """
    # M1: 包络周期冲击证据走 matched_reference 分流, 绕开静态 ontology 的 planet 0.90 无差别映射。
    if evidence.evidence_type in _ENVELOPE_TYPES:
        return _map_envelope_by_matched_peaks(evidence, quality_state=quality_state)
    # 修法三.1: gmf_sideband_pattern 有 per_spacing 判别数据时按间距归属分流 (无则回落静态路径)。
    if evidence.evidence_type == "gmf_sideband_pattern":
        routed = _map_gmf_sideband_by_spacing(evidence, quality_state=quality_state)
        if routed is not None:
            return routed
    # P1-1: peak_theory_match 按 grouped_matches 参照归属分流 (GMF 中心线不定位成员)。
    if evidence.evidence_type == "peak_theory_match":
        routed = _map_peak_theory_by_groups(evidence, quality_state=quality_state)
        if routed is not None:
            return routed
    # P1-1: cepstral 间距按 matched_spacings 参照归属分流。
    if evidence.evidence_type == "cepstral_sideband_spacing":
        routed = _map_cepstral_by_matched_spacing(evidence, quality_state=quality_state)
        if routed is not None:
            return routed
    # P1-1 后续: planetary_tsa 各行星 RMS 离散度 → 载荷分配不均第二支持域。
    if evidence.evidence_type == "planetary_tsa_evidence":
        routed = _map_planetary_tsa_dispersion(evidence, quality_state=quality_state)
        if routed is not None:
            return routed

    rules = support_rules_for_evidence(evidence.evidence_type)
    supports: list[dict[str, Any]] = []
    refutes: list[dict[str, Any]] = []
    warnings: list[str] = []

    for rule in rules:
        adjusted = adjust_strength_by_context(
            evidence=evidence,
            base_strength=abs(rule.weight),
            quality_state=quality_state,
        )
        if rule.weight >= 0:
            # E2 延伸: "only" 假设的静态路由在多族证据面前失分 (×0.75)。
            if rule.hypothesis_name == "carrier_modulation_only" and evidence.evidence_type in {
                "gmf_sideband_pattern",
                "peak_theory_match",
            }:
                discount = _carrier_only_multifamily_discount(evidence)
                if discount < 1.0:
                    adjusted *= discount
                    warnings.append(
                        f"E2: {evidence.evidence_type} 显示多个非 carrier 参照族命中, carrier_modulation_only 支持 ×{discount}"
                    )
            ceiling = COMPONENT_FAULT_CEILINGS.get(evidence.evidence_type)
            if ceiling is not None and rule.hypothesis_name in {
                "sun_gear_local_fault",
                "ring_gear_local_fault",
                "planet_gear_local_fault",
                "planet_bearing_fault",
            }:
                if adjusted > ceiling:
                    warnings.append(
                        f"{evidence.evidence_type} 对具体故障 {rule.hypothesis_name} 强度被截断为 {ceiling}"
                    )
                    adjusted = ceiling
            supports.append(
                {
                    "hypothesis": rule.hypothesis_name,
                    "strength": adjusted,
                    "reason": rule.rationale,
                }
            )
        else:
            refutes.append(
                {
                    "hypothesis": rule.hypothesis_name,
                    "strength": adjusted,
                    "reason": rule.rationale,
                }
            )

    # 把 evidence 自带的 supports / refutes 也合并进来
    for raw in evidence.supports:
        supports.append(
            {
                "hypothesis": raw.hypothesis,
                "strength": float(raw.support_strength),
                "reason": "evidence-attached supports entry",
            }
        )
    for raw in evidence.refutes:
        strength = float(raw.support_strength)
        # E6 对称化 (P0-3, 故障诊断分析优化.md): 行星箱时变传递路径对 sun/ring/planet
        # 都有冲击抹平效应 (planet 最强, 但 sun/ring 亦受啮合线能量稀释影响 ——
        # 实测 sun1200 全局 K=3.03 而带内 K=7.71)。冲击性类证据对**所有**局部故障
        # 只记弱反证 (×0.5), 不再对 planet 单独豁免。
        # 适用: 旧 baseline_impulsiveness (兼容历史 evidence 回放) 与新
        # band_impulsiveness_assessment (impulsiveness_coverage_check, P0-2)。
        if (
            evidence.evidence_type in {"baseline_impulsiveness", "band_impulsiveness_assessment"}
            and raw.hypothesis in {
                "sun_gear_local_fault",
                "ring_gear_local_fault",
                "planet_gear_local_fault",
                "planet_bearing_fault",
            }
        ):
            refutes.append(
                {
                    "hypothesis": raw.hypothesis,
                    "strength": strength * 0.5,
                    "reason": "E6-symmetric: 冲击性证据对局部故障统一记弱反证 (×0.5); 时变传递路径/啮合线稀释均可抹平冲击",
                }
            )
            continue
        # C3 (PoC改进建议): 无 tach 的 TSA "残差无冲击"很大程度是相位漂移伪影
        # (0.12% 转速误差 × 数千周期 → 冲击在平均中去相关), 对局部故障的反证 ×0.3。
        if (
            evidence.evidence_type in {"synchronous_average_structure", "tsa_residual_indicator", "tsa_residual_signal"}
            and (evidence.observed or {}).get("tach_based") is False
            and raw.hypothesis in {
                "sun_gear_local_fault",
                "ring_gear_local_fault",
                "planet_gear_local_fault",
                "planet_bearing_fault",
            }
        ):
            refutes.append(
                {
                    "hypothesis": raw.hypothesis,
                    "strength": strength * 0.3,
                    "reason": "C3: tacholess TSA 的冲击缺席受相位漂移抹平, 反证权重 ×0.3",
                }
            )
            continue
        refutes.append(
            {
                "hypothesis": raw.hypothesis,
                "strength": strength,
                "reason": "evidence-attached refutes entry",
            }
        )

    return {"supports": supports, "refutes": refutes, "warnings": warnings}
