from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_report_id, new_report_section_id
from report.html_renderer import HTMLRenderer
from report.markdown_renderer import MarkdownRenderer
from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _make_report() -> tuple[ReportRecord, list[ReportSection]]:
    report = ReportRecord(
        report_id=new_report_id(),
        session_id="DS_1",
        agent_run_id="ARUN_1",
        report_type="default_diagnosis_report",
        template_name="default_diagnosis_report",
        title="测试报告",
        status="approved",
        language="zh",
        version=2,
        created_at=_now(),
    )
    sections = [
        ReportSection(
            section_id=new_report_section_id(),
            report_id=report.report_id,
            section_type="executive_summary",
            title="执行摘要",
            order_index=0,
            content_markdown="本报告基于会话 DS_1。",
            created_at=_now(),
        ),
        ReportSection(
            section_id=new_report_section_id(),
            report_id=report.report_id,
            section_type="limitations",
            title="局限性",
            order_index=1,
            content_markdown="- 缺少转速信号\n- 数据时长有限",
            created_at=_now(),
        ),
    ]
    return report, sections


def test_markdown_renderer_includes_header_and_sections():
    report, sections = _make_report()
    md = MarkdownRenderer().render(report, sections)
    assert "# 测试报告" in md
    assert "执行摘要" in md
    assert "缺少转速信号" in md
    assert "版本：2" in md


def test_html_renderer_escapes_and_lists():
    report, sections = _make_report()
    report.title = '测试 <script>alert(1)</script> & 报告'
    html = HTMLRenderer().render(report, sections)
    assert "<title>测试 &lt;script&gt;alert(1)&lt;/script&gt; &amp; 报告 · Engineering Atlas</title>" in html
    assert "<script>alert(1)</script>" not in html
    assert "<ul>" in html
    assert "<li>缺少转速信号</li>" in html
