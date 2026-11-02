"""hypothesis_evidence_matrix 报告小节（方案 B, 故障可解释性证据链.md §2.3）单元测试。"""
from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_report_section_id
from report.report_section_builder import ReportSectionBuilder
from schemas.report_section_schema import ReportSection


def _section() -> ReportSection:
    return ReportSection(
        section_id=new_report_section_id(),
        report_id="REPORT_1",
        section_type="hypothesis_evidence_matrix",
        title="假设-证据矩阵（按假设纵切）",
        order_index=9,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )


def _context() -> dict:
    return {
        "hypothesis_evidence_map": {
            "session_id": "DS_1",
            "hypotheses": [
                {
                    "hypothesis_id": "HYP_1",
                    "name": "sun_gear_local_fault",
                    "current_score": 0.61,
                    "confidence_level": "medium",
                    "prior": 0.10,
                    "status": "active",
                    "badges": [{"key": "member_discrimination", "value": "present"}],
                    "breakdown": {
                        "prior": 0.102,
                        "support_sum": 0.62,
                        "contradiction_penalty": 0.0,
                        "missing_penalty": 0.10,
                        "consistency_bonus": 0.08,
                        "deterministic_score": 0.61,
                        "llm_delta": 0.0,
                    },
                    "supporting": [
                        {
                            "evidence_id": "EV_1",
                            "evidence_type": "envelope_periodic_impulse",
                            "method": "envelope_spectrum",
                            "confidence_hint": 0.85,
                            "created_at": None,
                            "edge_weight": 0.55,
                            "edge_rationale": "M1/E1: envelope 峰按 matched_reference 分流",
                            "summary": {
                                "band": [6950.0, 7450.0],
                                "band_role": "impulsive_candidate",
                                "matched_peaks": [{"hz": 15.144, "ref": "sun_relative_to_carrier", "err": 0.0001}],
                                "families": [{"name": "sun_relative_to_carrier", "completeness": 3, "shape": "irregular"}],
                            },
                            "quality_flags": [],
                        }
                    ],
                    "contradicting": [
                        {
                            "evidence_id": "EV_2",
                            "evidence_type": "band_impulsiveness_assessment",
                            "method": "impulsiveness_coverage_check",
                            "confidence_hint": 0.7,
                            "created_at": None,
                            "edge_weight": 0.10,
                            "edge_rationale": "E6-symmetric: 冲击性证据对局部故障统一记弱反证 (×0.5)",
                            "summary": {"metrics": {"max_band_kurtosis": 3.1}},
                            "quality_flags": [],
                        }
                    ],
                },
                {
                    "hypothesis_id": "HYP_2",
                    "name": "carrier_modulation_only",
                    "current_score": 0.35,
                    "confidence_level": "low",
                    "prior": 0.068,
                    "status": "active",
                    "badges": [],
                    "breakdown": {"prior": 0.068, "support_sum": 0.19, "deterministic_score": 0.35},
                    "supporting": [
                        {
                            "evidence_id": "EV_3",
                            "evidence_type": "baseline_impulsiveness",
                            "method": "baseline_impulsiveness_check",
                            "confidence_hint": 0.5,
                            "created_at": None,
                            "edge_weight": 0.19,
                            "edge_rationale": "evidence-attached supports entry",
                            "summary": {"metrics": {"kurtosis": 2.92, "impulsiveness_band": "low"}},
                            "quality_flags": ["impulsiveness_low"],
                        }
                    ],
                    "contradicting": [],
                },
                {
                    "hypothesis_id": "HYP_3",
                    "name": "load_fluctuation",
                    "current_score": 0.05,
                    "confidence_level": "low",
                    "prior": 0.068,
                    "status": "active",
                    "badges": [],
                    "breakdown": {},
                    "supporting": [],
                    "contradicting": [],
                },
            ],
        }
    }


def test_matrix_renders_details_per_hypothesis() -> None:
    md = ReportSectionBuilder().build_hypothesis_evidence_matrix(_section(), _context(), [])
    # top1 默认展开, 每个有证据的假设一个 details 块
    assert '<details markdown="1" open>' in md
    assert md.count("<details") == 2  # 无证据的 load_fluctuation 被省略
    assert "sun_gear_local_fault" in md and "carrier_modulation_only" in md
    # 分数瀑布 + 徽章
    assert "prior 0.102 + support 0.620" in md
    assert "成员判别=present" in md
    # 支持/反证表格行: 方法/强度/关键观测/路由理由
    assert "| envelope_spectrum | envelope_periodic_impulse | +0.550 |" in md
    assert "15.14Hz→sun_relative_to_carrier" in md
    assert "带 6950–7450Hz (impulsive_candidate)" in md
    assert "| impulsiveness_coverage_check | band_impulsiveness_assessment | −0.100 |" in md
    # carrier 无反证 → 文案
    assert "反证：0 条" in md
    # 省略统计
    assert "其余 1 个假设" in md


def test_matrix_graceful_without_map() -> None:
    md = ReportSectionBuilder().build_hypothesis_evidence_matrix(_section(), {}, [])
    assert "证据链矩阵数据不可用" in md
