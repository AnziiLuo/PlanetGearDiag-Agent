from __future__ import annotations

from datetime import datetime, timezone

import yaml

from report.report_outline_builder import ReportOutlineBuilder


def test_outline_uses_default_template():
    builder = ReportOutlineBuilder()
    sections = builder.build_outline(
        report_id="REPORT_test",
        report_type="default_diagnosis_report",
        language="zh",
    )
    section_types = [s.section_type for s in sections]
    assert "executive_summary" == sections[0].section_type
    assert "limitations" in section_types
    assert "hypothesis_evidence_matrix" in section_types
    assert sections[0].title == "执行摘要"


def test_outline_can_skip_appendix():
    builder = ReportOutlineBuilder(template_config={
        "templates": {"default_diagnosis_report": {
            "sections": ["executive_summary", "appendix_tool_trace"]
        }}
    })
    full = builder.build_outline(report_id="REPORT_full", report_type="default_diagnosis_report")
    assert any(s.section_type == "appendix_tool_trace" for s in full)
    sections = builder.build_outline(
        report_id="REPORT_test",
        report_type="default_diagnosis_report",
        language="zh",
        include_appendix=False,
    )
    assert all(not s.section_type.startswith("appendix_") for s in sections)


def test_outline_short_template_has_fewer_sections():
    builder = ReportOutlineBuilder()
    full = builder.build_outline(
        report_id="r1", report_type="default_diagnosis_report", language="zh"
    )
    short = builder.build_outline(
        report_id="r2", report_type="short_summary_report", language="zh"
    )
    assert len(short) < len(full)


def test_outline_falls_back_to_default(tmp_path):
    config_path = tmp_path / "templates.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "templates": {
                    "default_diagnosis_report": {
                        "sections": ["executive_summary", "limitations"]
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    with config_path.open("r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    builder = ReportOutlineBuilder(template_config=config)
    sections = builder.build_outline(
        report_id="r3",
        report_type="not_a_real_template",
        language="en",
    )
    assert [s.section_type for s in sections] == ["executive_summary", "limitations"]
    assert sections[0].title == "Executive Summary"
    assert sections[1].title == "Limitations"


def test_outline_section_ids_unique():
    sections = ReportOutlineBuilder().build_outline(
        report_id="r4", report_type="default_diagnosis_report", language="zh"
    )
    ids = [s.section_id for s in sections]
    assert len(ids) == len(set(ids))
    for s in sections:
        assert isinstance(s.created_at, datetime)
