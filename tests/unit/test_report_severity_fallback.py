"""SEVERITY 徽章取值链路（2026-07-15 修复）单元测试。

根因: hypotheses 表无 severity 字段, conclusion/executive_summary 的
leader.get("severity") 恒 None → 徽章恒 unknown。修复: context 注入
severity_calibrator 确定性结果 (auto_severity), builder 回退消费。
"""
from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_report_section_id
from report.report_section_builder import ReportSectionBuilder
from schemas.report_section_schema import ReportSection


def _section(section_type: str) -> ReportSection:
    return ReportSection(
        section_id=new_report_section_id(),
        report_id="REPORT_1",
        section_type=section_type,  # type: ignore[arg-type]
        title=section_type,
        order_index=0,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )


def _context(auto_severity: dict | None) -> dict:
    ctx: dict = {
        "top_hypotheses": [
            {
                "name": "sun_gear_local_fault",
                "current_score": 0.61,
                "confidence_level": "medium",
                "supporting_evidence_ids": ["EV_1"],
                "score_breakdown": {},
            }
        ],
        "evidence": [],
        "contradictions": [],
    }
    if auto_severity is not None:
        ctx["auto_severity"] = auto_severity
    return ctx


def test_conclusion_severity_falls_back_to_auto_severity():
    section = _section("conclusion")
    ctx = _context({"severity": "moderate", "score": 0.4, "drivers": ["phasing_violation:0.44"]})
    md = ReportSectionBuilder().build_conclusion(section, ctx, [])
    assert section.content_json["severity"] == "moderate"
    # 正文含确定性严重度依据行
    assert "严重度（确定性评估）" in md and "moderate" in md
    assert "phasing_violation:0.44" in md


def test_executive_summary_severity_falls_back_to_auto_severity():
    section = _section("executive_summary")
    ctx = _context({"severity": "early_stage", "score": 0.2, "drivers": []})
    ReportSectionBuilder().build_executive_summary(section, ctx, [])
    assert section.content_json["severity"] == "early_stage"


def test_severity_unknown_without_auto_severity():
    """无 auto_severity（旧路径）时保持 unknown, 不抛错。"""
    section = _section("conclusion")
    ReportSectionBuilder().build_conclusion(section, _context(None), [])
    assert section.content_json["severity"] == "unknown"
