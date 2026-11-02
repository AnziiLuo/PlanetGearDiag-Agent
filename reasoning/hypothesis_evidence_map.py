"""按假设纵切的证据链视图（故障可解释性证据链.md §2.1，方案 C）。

单一 join 逻辑：hypotheses × evidence_objects × evidence_graph_edges，
供 API 端点（方案 A，前端 EvidenceChainPanel）与报告小节
hypothesis_evidence_matrix（方案 B）共用，防两处口径漂移。

口径约定：
- 证据集合以 ``hypotheses.supporting_evidence_ids`` / ``contradicting_evidence_ids``
  为准 —— 这是评分实际采用的（M2 去重后）集合；
- 每条边的强度/理由取 ``evidence_graph_edges.weight/rationale``（mapper 路由产物，
  含 M1 分流 / fc-梳守卫 / E6 对称弱反证等解释文案）；**不要**用 evidence 行自带的
  supports 原始值（不含 mapper 动态折扣）。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from db.repositories.evidence_graph_repository import EvidenceGraphRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository

# score_breakdown 中值得晋升为徽章的审计键（P1-1/P1-2 改造产物）。
_BADGE_KEYS = (
    "member_discrimination",
    "m7_low_impulsiveness_cap",
    "b1_member_localizer_uncapped",
    "e1_family_localizer",
    "e2_family_completeness_exempt",
)
_BREAKDOWN_KEYS = (
    "prior",
    "support_sum",
    "contradiction_penalty",
    "missing_penalty",
    "consistency_bonus",
    "deterministic_score",
    "llm_delta",
)
# 类型感知的关键指标白名单（observed → summary.metrics，存在才带出）。
_METRIC_KEYS = (
    "violation_energy_ratio",
    "max_band_kurtosis",
    "verdict",
    "deviation_percent",
    "refined_speed_scale",
    "kurtosis",
    "impulsiveness_band",
    "repeatability_score",
)


def _badge_value(value: Any) -> Any:
    """徽章值压缩为可展示的标量/短字符串。"""
    if isinstance(value, dict):
        for key in ("mode", "reason", "family", "to"):
            if key in value:
                return value[key]
        return "present"
    if isinstance(value, list):
        return f"{len(value)} items"
    return value


def _peak_kind(ref: str) -> str:
    """参照名 → 语义类别（确定性词典，与 mapper `_envelope_reference_support` 优先级同构）。

    前端/报告据此上色与生成"本卡解读"——这些解释是固定领域知识，不需要 LLM：
    - member_line_*: 成员唯一线（可定位构件）；
    - ring_line_degenerate: ring 特征 = N·fc，与载波 4 次谐波简并，需相位类佐证；
    - geo_fingerprint: 太阳轮绝对转频族 = 几何偏差（偏心/跳动）指纹（E7）；
    - combo_tone: f_srel±m·fc 组合音 = 调制的再调制（载荷不均/几何偏差方向）；
    - carrier_family: 载波系调制（fc 谐波/planet_pass），健康行星箱也有，不定位成员。
    """
    n = (ref or "").strip().lower()
    if not n:
        return "other"
    if "planet_spin" in n or "planet_local_fault" in n:
        return "member_line_planet"
    if "ring_local_fault" in n:
        return "ring_line_degenerate"
    if "sun_rotation_abs" in n:
        return "geo_fingerprint"
    if "sun_relative" in n and any(op in n for op in ("+", "-", "*")):
        return "combo_tone"
    if "sun" in n:
        return "member_line_sun"
    if "ring" in n:
        return "member_line_ring"
    if "carrier" in n or "planet_pass" in n:
        return "carrier_family"
    return "other"


# 族形态 → 判读键（确定性；物理含义见 evidence_builders.common / mapper E1/E7 注释）。
_SHAPE_READING = {
    "np_enhanced": "np_impulse",      # N_p 次成员增强 = N_p 离散冲击（局部齿故障形态）
    "monotonic_decay": "geo_decay",   # 单调衰减 = 强 AM 失真谐波（几何偏差/偏心形态）
    "irregular": "irregular",
    "single": "single",
}


def _evidence_summary(observed: dict[str, Any]) -> dict[str, Any]:
    """从 observed 提取人读的一行摘要（频带 / 匹配峰 / 谐波族 / 关键指标）。"""
    summary: dict[str, Any] = {}
    band = observed.get("selected_band")
    if isinstance(band, (list, tuple)) and len(band) == 2:
        summary["band"] = [round(float(band[0]), 2), round(float(band[1]), 2)]
    if observed.get("band_role"):
        summary["band_role"] = observed.get("band_role")

    matched: list[dict[str, Any]] = []
    for p in observed.get("top_peaks") or []:
        if not isinstance(p, dict) or not p.get("matched_reference"):
            continue
        try:
            hz = round(float(p.get("x_value")), 4)
        except (TypeError, ValueError):
            continue
        entry: dict[str, Any] = {
            "hz": hz,
            "ref": p["matched_reference"],
            "kind": _peak_kind(str(p["matched_reference"])),
        }
        err = p.get("relative_error")
        if isinstance(err, (int, float)):
            entry["err"] = round(float(err), 6)
        matched.append(entry)
        if len(matched) >= 3:
            break
    if matched:
        summary["matched_peaks"] = matched

    families: list[dict[str, Any]] = []
    for fam in observed.get("family_summary") or []:
        if not isinstance(fam, dict):
            continue
        try:
            completeness = int(fam.get("family_completeness") or 0)
        except (TypeError, ValueError):
            continue
        if completeness < 2:
            continue
        shape = fam.get("shape")
        families.append(
            {
                "name": fam.get("name"),
                "completeness": completeness,
                "shape": shape,
                "kind": _peak_kind(str(fam.get("name") or "")),
                "reading": _SHAPE_READING.get(str(shape or ""), "irregular"),
            }
        )
    families.sort(key=lambda f: -f["completeness"])
    if families:
        summary["families"] = families[:2]

    metrics = {k: observed[k] for k in _METRIC_KEYS if observed.get(k) is not None}
    if metrics:
        summary["metrics"] = metrics
    return summary


def assemble_hypothesis_evidence_map(
    hypotheses: list[Any],
    evidences: list[Any],
    edges: list[Any],
    session_id: str,
) -> dict[str, Any]:
    """核心组装（纯函数，schema 对象入参；契约见 故障可解释性证据链.md §2.1）。

    ``build_hypothesis_evidence_map`` 负责从 db 取数后调本函数；
    report_context_builder 已持有三张表的列表，直接调本函数零额外查询（方案 B）。
    """
    hyps = sorted(hypotheses, key=lambda h: h.current_score, reverse=True)
    evidence_by_id = {ev.evidence_id: ev for ev in evidences}
    # 边索引: (source_evidence_id, target hyp id/name, relation 归一化) → (weight, rationale)
    edge_index: dict[tuple[str, str, str], tuple[float, str]] = {}
    for edge in edges:
        relation = "contradicts" if "contra" in (edge.relation or "") or "refut" in (edge.relation or "") else "supports"
        edge_index[(edge.source_id, edge.target_id, relation)] = (
            float(edge.weight or 0.0),
            edge.rationale or "",
        )

    def _cards(hyp, evidence_ids: list[str], relation: str) -> list[dict[str, Any]]:
        cards: list[dict[str, Any]] = []
        for eid in evidence_ids or []:
            ev = evidence_by_id.get(eid)
            if ev is None:
                continue
            weight, rationale = edge_index.get(
                (eid, hyp.hypothesis_id, relation),
                edge_index.get((eid, hyp.name, relation), (None, "")),
            )
            observed = ev.observed if isinstance(ev.observed, dict) else {}
            cards.append(
                {
                    "evidence_id": eid,
                    "evidence_type": ev.evidence_type,
                    "method": ev.method,
                    "confidence_hint": ev.confidence_hint,
                    "created_at": ev.created_at.isoformat() if getattr(ev, "created_at", None) else None,
                    "edge_weight": round(weight, 4) if isinstance(weight, (int, float)) else None,
                    "edge_rationale": rationale,
                    "summary": _evidence_summary(observed),
                    "quality_flags": list(ev.quality_flags or [])[:4],
                }
            )
        return cards

    out: list[dict[str, Any]] = []
    for hyp in hyps:
        breakdown_raw = hyp.score_breakdown or {}
        badges = [
            {"key": key, "value": _badge_value(breakdown_raw[key])}
            for key in _BADGE_KEYS
            if key in breakdown_raw
        ]
        out.append(
            {
                "hypothesis_id": hyp.hypothesis_id,
                "name": hyp.name,
                "description": hyp.description,
                "current_score": round(float(hyp.current_score), 4),
                "confidence_level": hyp.confidence_level,
                "prior": round(float(hyp.prior), 4),
                "status": hyp.status,
                "badges": badges,
                "breakdown": {k: breakdown_raw.get(k) for k in _BREAKDOWN_KEYS if k in breakdown_raw},
                "supporting": _cards(hyp, hyp.supporting_evidence_ids or [], "supports"),
                "contradicting": _cards(hyp, hyp.contradicting_evidence_ids or [], "contradicts"),
            }
        )
    return {"session_id": session_id, "hypotheses": out}


def build_hypothesis_evidence_map(db: Session, session_id: str) -> dict[str, Any]:
    """db 薄包装：取三张表后调 ``assemble_hypothesis_evidence_map``（API 端点用）。"""
    return assemble_hypothesis_evidence_map(
        hypotheses=HypothesisRepository(db).list_by_session(session_id),
        evidences=EvidenceRepository(db).list_by_session(session_id),
        edges=EvidenceGraphRepository(db).list_by_session(session_id),
        session_id=session_id,
    )
