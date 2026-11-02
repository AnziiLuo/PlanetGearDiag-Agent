from __future__ import annotations

from pathlib import Path

from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection

from report.html_renderer import HTMLRenderer


class PDFRenderer:
    """PDF renderer with graceful fallback.

    Tries WeasyPrint first; if unavailable falls back to a plain HTML file with
    a `.pdf` extension and reports a warning. Stage 7 plan calls this out as
    acceptable for the initial implementation.
    """

    def __init__(self, html_renderer: HTMLRenderer | None = None) -> None:
        self.html_renderer = html_renderer or HTMLRenderer()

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
        html = self.html_renderer.render(report, sections, citations)
        try:
            from weasyprint import HTML  # type: ignore

            HTML(string=html).write_pdf(str(output_path))
        except Exception as exc:  # pragma: no cover - depends on optional dep
            warnings.append(
                f"weasyprint unavailable ({exc!s}); fell back to HTML wrapped in .pdf"
            )
            output_path.write_text(html, encoding="utf-8")
        return output_path, warnings
