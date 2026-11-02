"""阶段四:反证检测器。

按 ``configs/contradiction_rules.yaml`` 的语义,在 deterministic 规则下
检查"高置信定位具体齿轮故障"等过度解释场景,并产出 ContradictionRecord。

当前实现内置 5 类规则:
1. ``missing_mesh_family_support``  : 齿轮假设缺少 mesh/order/envelope/TSA 家族证据
2. ``variable_speed_fft_dependency``: 变速条件下用 FFT 作为主要支持
3. ``reference_unreliable``         : 在低可靠性参考下高置信定位具体齿轮故障
4. ``envelope_lacks_theoretical_match``: 包络峰已对理论参照匹配但无命中
5. ``single_domain_local_fault_support``: 局部齿轮故障只由单一证据域支撑

阶段 4 第一版不依赖 LLM。后续可以接入 LLM Critic,但规则层必须保留。
"""
from __future__ import annotations

from core.ids import new_contradiction_id
from schemas.evidence_schema import EvidenceObject
from schemas.hypothesis_schema import ContradictionRecord, HypothesisState


def detect_contradictions(
    session_id: str,
    hypothesis: HypothesisState,
    evidences: list[EvidenceObject],
    quality_state: dict[str, object],
    theoretical_reference_summary: dict[str, object],
) -> list[ContradictionRecord]:
    """对单个假设运行反证规则,返回触发的 ContradictionRecord 列表。

    输入:
    - ``hypothesis``                  : 待检查的 HypothesisState
    - ``evidences``                   : 整个会话的 evidence 列表
    - ``quality_state``               : 数据质量摘要(speed_variation 等)
    - ``theoretical_reference_summary``: 物理参照摘要(reliability 字段)

    输出:
    - 触发的反证记录列表;若无触发则返回空列表。
    """
    contradictions: list[ContradictionRecord] = []
    evidence_types = {item.evidence_type: item for item in evidences}
    evidence_by_id = {item.evidence_id: item for item in evidences}
    # 当前假设依赖的 evidence_type 集合
    support_types = {
        item.evidence_type
        for item in evidences
        if item.evidence_id in hypothesis.supporting_evidence_ids
    }

    # 规则 1:齿轮假设缺少 mesh/order/envelope/TSA 家族证据
    if hypothesis.name in {"sun_gear_local_fault", "ring_gear_local_fault", "planet_gear_local_fault"}:
        mesh_related = {
            "gmf_sideband_pattern",
            "peak_theory_match",
            "envelope_periodic_impulse",
            "squared_envelope_periodic_impulse",
            "order_domain_peak_family",
            "order_envelope_periodic_impulse",
            "synchronous_average_structure",
        }
        if not support_types.intersection(mesh_related) and hypothesis.current_score >= 0.40:
            evidence_id = next(iter(hypothesis.supporting_evidence_ids or ["none"]))
            contradictions.append(
                ContradictionRecord(
                    contradiction_id=new_contradiction_id(),
                    session_id=session_id,
                    hypothesis_id=hypothesis.hypothesis_id,
                    evidence_id=evidence_id,
                    rule_name="missing_mesh_family_support",
                    severity="medium",
                    message="Gear-specific hypothesis lacks mesh/order/envelope/TSA support.",
                )
            )

        # P5: 包络谱若已经跑过但 dominant peaks 没有理论匹配,只能弱反驳局部齿故障;
        # 不正向支持 structural_resonance/external_source,避免"缺证据 = 正向证据"。
        if _has_usable_theoretical_reference(theoretical_reference_summary):
            envelope_evidences = [
                ev for ev in evidences
                if ev.evidence_type in {"envelope_periodic_impulse", "squared_envelope_periodic_impulse"}
            ]
            for ev in envelope_evidences:
                obs = ev.observed or {}
                top_peaks = obs.get("top_peaks") or []
                if "matched_reference_count" not in obs:
                    continue
                try:
                    matched_count = int(obs.get("matched_reference_count") or 0)
                except (TypeError, ValueError):
                    continue
                has_observed_peaks = bool(top_peaks)
                if has_observed_peaks and matched_count == 0 and hypothesis.current_score >= 0.40:
                    contradictions.append(
                        ContradictionRecord(
                            contradiction_id=new_contradiction_id(),
                            session_id=session_id,
                            hypothesis_id=hypothesis.hypothesis_id,
                            evidence_id=ev.evidence_id,
                            rule_name="envelope_lacks_theoretical_match",
                            severity="medium",
                            message=(
                                "Envelope peaks do not match theoretical mesh/sideband references; "
                                "this weakens a local gear fault conclusion."
                            ),
                        )
                    )
                    break

        # P5: 高置信/中高分的局部故障不能只靠单一证据域。
        if hypothesis.current_score >= 0.55:
            support_domains: set[str] = set()
            for eid in hypothesis.supporting_evidence_ids or []:
                ev = evidence_by_id.get(eid)
                if ev is None:
                    continue
                etype = ev.evidence_type
                if "order" in etype:
                    support_domains.add("order")
                elif "envelope" in etype:
                    support_domains.add("envelope")
                elif "tsa" in etype or "synchronous" in etype:
                    support_domains.add("tsa")
                else:
                    support_domains.add("spectral")
            if len(support_domains) < 2:
                evidence_id = next(iter(hypothesis.supporting_evidence_ids or ["none"]))
                contradictions.append(
                    ContradictionRecord(
                        contradiction_id=new_contradiction_id(),
                        session_id=session_id,
                        hypothesis_id=hypothesis.hypothesis_id,
                        evidence_id=evidence_id,
                        rule_name="single_domain_local_fault_support",
                        severity="medium",
                        message="Local gear fault hypothesis lacks cross-domain corroboration.",
                    )
                )

    # 规则 2:变速条件下使用 FFT 作为主要支持
    speed_variation = quality_state.get("speed_variation", {})
    if (
        speed_variation.get("is_variable_speed")
        and hypothesis.name in {"sun_gear_local_fault", "ring_gear_local_fault"}
        and "psd_peak_family" in support_types
    ):
        evidence_id = evidence_types.get("psd_peak_family", next(iter(evidence_types.values()), None))
        contradictions.append(
            ContradictionRecord(
                contradiction_id=new_contradiction_id(),
                session_id=session_id,
                hypothesis_id=hypothesis.hypothesis_id,
                evidence_id=evidence_id.evidence_id if hasattr(evidence_id, "evidence_id") else "none",
                rule_name="variable_speed_fft_dependency",
                severity="medium",
                message="Variable-speed condition weakens FFT-only support for a gear-specific conclusion.",
            )
        )

    # 规则 3:理论参照可靠性低 + 齿轮假设 + 高分数
    if (
        theoretical_reference_summary.get("reliability") in {"low", "insufficient"}
        and hypothesis.name in {"sun_gear_local_fault", "ring_gear_local_fault", "planet_gear_local_fault"}
        and hypothesis.current_score >= 0.40
    ):
        evidence_id = next(iter(hypothesis.supporting_evidence_ids or ["none"]))
        contradictions.append(
            ContradictionRecord(
                contradiction_id=new_contradiction_id(),
                session_id=session_id,
                hypothesis_id=hypothesis.hypothesis_id,
                evidence_id=evidence_id,
                rule_name="reference_unreliable",
                severity="high",
                message="Gear-specific conclusion relies on low-reliability physical reference.",
            )
        )
    return contradictions


def _has_usable_theoretical_reference(summary: dict[str, object]) -> bool:
    """Return true only when a failed theory match is interpretable."""
    if not isinstance(summary, dict) or not summary:
        return False
    if summary.get("reliability") in {"low", "insufficient"}:
        return False
    gmf = summary.get("gmf_hz", summary.get("mesh_frequency_hz"))
    try:
        if float(gmf) > 0:
            return True
    except (TypeError, ValueError):
        pass
    harmonics = summary.get("gmf_harmonics_hz") or []
    return isinstance(harmonics, list) and bool(harmonics)
