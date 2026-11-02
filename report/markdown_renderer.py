from __future__ import annotations

from report.localization import localized_report, tr

from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection


class MarkdownRenderer:
    """Render the structured report into Markdown text."""

    @localized_report
    def render(
        self,
        report: ReportRecord,
        sections: list[ReportSection],
        citations: list[dict] | None = None,
    ) -> str:
        lines: list[str] = []
        lines.append(f"# {report.title}")
        lines.append("")
        lines.append(tr("原始设备名称、用户输入、文献摘录、审计记录与已有图像保留其原始语言。"))
        lines.append("")
        lines.append(tr('- 报告编号：{_0}').format(_0=(report.report_id)))
        lines.append(tr('- 会话编号：{_0}').format(_0=(report.session_id)))
        if report.agent_run_id:
            lines.append(f"- AgentRun：{report.agent_run_id}")
        lines.append(tr('- 模板：{_0}').format(_0=(report.template_name)))
        lines.append(tr('- 状态：{_0}').format(_0=(report.status)))
        lines.append(tr('- 版本：{_0}').format(_0=(report.version)))
        lines.append("")

        for section in sorted(sections, key=lambda s: s.order_index):
            lines.append(f"## {section.title}")
            lines.append("")
            content = (section.content_markdown or "").strip()
            if content:
                lines.append(content)
            else:
                lines.append(tr('（暂无内容）'))
            lines.append("")

        if citations:
            lines.append(tr('## 引用列表'))
            for c in citations:
                authors = ", ".join(c.get("authors") or [])
                title = c.get("title") or ""
                year = c.get("year") or ""
                lines.append(f"- {authors} ({year}). {title}")
        return "\n".join(lines).strip() + "\n"
