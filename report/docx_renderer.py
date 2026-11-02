from __future__ import annotations

from report.localization import localized_report, tr

import re
from pathlib import Path

from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection

from report.markdown_renderer import MarkdownRenderer

_SUMMARY_RE = re.compile(r"<summary>(.*?)</summary>", re.DOTALL)
_DETAILS_TAG_RE = re.compile(r"</?details[^>]*>")


def _strip_details_markup(text: str) -> str:
    """DOCX 不解析 HTML: <details>/<summary> 折叠标签剥成纯文本 (summary 文本保留)."""
    text = _SUMMARY_RE.sub(r"\1", text)
    return _DETAILS_TAG_RE.sub("", text)


class DOCXRenderer:
    """DOCX renderer with graceful fallback.

    Uses python-docx when available. Otherwise writes the Markdown rendition to
    a `.docx` extension file (still readable as text) and reports a warning.
    """

    def __init__(self, markdown_renderer: MarkdownRenderer | None = None) -> None:
        self.markdown_renderer = markdown_renderer or MarkdownRenderer()

    @localized_report
    def render_to_file(
        self,
        report: ReportRecord,
        sections: list[ReportSection],
        output_path: str | Path,
        citations: list[dict] | None = None,
    ) -> tuple[Path, list[str]]:
        warnings: list[str] = []
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            from docx import Document  # type: ignore

            doc = Document()
            doc.add_heading(report.title, 0)
            for section in sorted(sections, key=lambda s: s.order_index):
                doc.add_heading(section.title, level=1)
                content = _strip_details_markup(section.content_markdown or "")
                for paragraph in content.split("\n\n"):
                    if paragraph.strip():
                        doc.add_paragraph(paragraph.strip())
            if citations:
                doc.add_heading(tr('引用列表'), level=1)
                for c in citations:
                    authors = ", ".join(c.get("authors") or [])
                    title = c.get("title") or ""
                    year = c.get("year") or ""
                    doc.add_paragraph(f"{authors} ({year}) {title}")
            doc.save(str(output_path))
        except Exception as exc:  # pragma: no cover - depends on optional dep
            warnings.append(
                f"python-docx unavailable ({exc!s}); fell back to Markdown wrapped in .docx"
            )
            output_path.write_text(
                _strip_details_markup(self.markdown_renderer.render(report, sections, citations)),
                encoding="utf-8",
            )
        return output_path, warnings
