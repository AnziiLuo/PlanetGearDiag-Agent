from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from core.config import get_settings
from core.ids import new_report_export_id
from db.repositories.artifact_repository import ArtifactRepository
from db.repositories.citation_repository import CitationRepository
from db.repositories.report_export_repository import ReportExportRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.report_section_repository import ReportSectionRepository
from db.repositories.report_validation_repository import ReportValidationRepository
from report.docx_renderer import DOCXRenderer
from report.html_renderer import HTMLRenderer
from report.markdown_renderer import MarkdownRenderer
from report.pdf_renderer import PDFRenderer
from schemas.report_export_schema import ReportExportRecord, ReportExportRequest


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ext_for(format_: str) -> str:
    return {"markdown": "md", "html": "html", "pdf": "pdf", "docx": "docx", "json": "json"}[format_]


def _content_type_for(format_: str) -> str:
    return {
        "markdown": "text/markdown",
        "html": "text/html",
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "json": "application/json",
    }[format_]


class ReportExportService:
    """High-level service: render a report to disk and persist the export record."""

    def __init__(
        self,
        db: Session,
        markdown_renderer: MarkdownRenderer | None = None,
        html_renderer: HTMLRenderer | None = None,
        pdf_renderer: PDFRenderer | None = None,
        docx_renderer: DOCXRenderer | None = None,
        artifact_root: str | Path | None = None,
    ) -> None:
        self.db = db
        self.markdown_renderer = markdown_renderer or MarkdownRenderer()
        self.artifact_root = Path(artifact_root) if artifact_root else Path(get_settings().artifact_root)
        # HTMLRenderer 需要 artifact_root + ArtifactRepository 做 base64 inline.
        # 调用方可显式传入 html_renderer 覆盖默认 (例如关闭 embed_images 用作 iframe 嵌入).
        self.html_renderer = html_renderer or HTMLRenderer(
            artifact_root=self.artifact_root,
            artifact_repo=ArtifactRepository(db),
            embed_images=True,
        )
        self.pdf_renderer = pdf_renderer or PDFRenderer(self.html_renderer)
        self.docx_renderer = docx_renderer or DOCXRenderer(self.markdown_renderer)

        self.report_repo = ReportRepository(db)
        self.section_repo = ReportSectionRepository(db)
        self.export_repo = ReportExportRepository(db)
        self.citation_repo = CitationRepository(db)
        self.validation_repo = ReportValidationRepository(db)

    def export(self, request: ReportExportRequest) -> ReportExportRecord:
        report = self.report_repo.get(request.report_id)
        if report is None:
            raise ValueError(f"report {request.report_id} not found")
        # 修法六.1 (固定覆盖链问题分析 §11) + P2 导出闸收紧 (故障诊断分析优化.md):
        # validation=failed 一律默认拒绝导出 —— 不再要求 issue 带 blocking_finalization
        # 标记 (S1 案例: forbidden_phrase high issue 无该标记, failed 报告照样导出)。
        # force=True 为显式逃生门, 导出内容带"验证未通过"横幅且 export 记录留痕。
        latest_validation = self.validation_repo.get_latest_by_report(report.report_id)
        all_issues = latest_validation.issues if latest_validation else []
        blocking_issues = [
            i
            for i in all_issues
            if i.blocking_finalization or str(getattr(i, "severity", "")).lower() == "high"
        ]
        validation_blocked = (
            latest_validation is not None and latest_validation.status == "failed"
        ) or report.status == "validation_failed"
        if validation_blocked and not request.force:
            rule_names = sorted({i.rule_name for i in blocking_issues}) or ["validation_failed"]
            raise ValueError(
                f"report {report.report_id} failed validation with {len(blocking_issues)} "
                f"high/blocking issue(s) ({', '.join(rule_names)}); "
                "resolve them or pass force=True to export with a failure banner"
            )
        sections = self.section_repo.list_by_report(report.report_id)
        warnings: list[str] = []
        if validation_blocked and request.force:
            issue_msgs = [i.message for i in blocking_issues[:3]] or ["validation status = failed"]
            banner = (
                "> ⚠️ **验证未通过（强制导出）**：本报告存在 "
                f"{max(len(blocking_issues), 1)} 条验证问题"
                f"（{'; '.join(issue_msgs)}），"
                "内容未经验证放行，仅供内部核查。\n\n"
            )
            if report.language == "en":
                rules = "; ".join(sorted({issue.rule_name for issue in blocking_issues})) or "validation_failed"
                banner = (
                    "> **Validation failed (forced export)**: "
                    f"{max(len(blocking_issues), 1)} unresolved validation issue(s) ({rules}). "
                    "This content has not been cleared for release and is for internal review only.\n\n"
                )
            if sections:
                first = sections[0].model_copy(deep=True)
                first.content_markdown = banner + (first.content_markdown or "")
                sections = [first] + sections[1:]
            warnings.append(
                f"exported_with_failures: {max(len(blocking_issues), 1)} validation issue(s) unresolved"
            )
        citations = (
            [c.model_dump(mode="json") for c in self.citation_repo.list_by_session(report.session_id)]
            if request.include_citations
            else None
        )
        if not request.include_appendix:
            sections = [s for s in sections if not s.section_type.startswith("appendix_")]

        rel_path = Path(report.session_id) / "report_export" / f"{report.report_id}_v{report.version}.{_ext_for(request.format)}"
        full_path = self.artifact_root / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)

        if request.format == "markdown":
            text = self.markdown_renderer.render(report, sections, citations)
            full_path.write_text(text, encoding="utf-8")
        elif request.format == "html":
            html = self.html_renderer.render(report, sections, citations)
            full_path.write_text(html, encoding="utf-8")
        elif request.format == "pdf":
            _, render_warnings = self.pdf_renderer.render_to_file(report, sections, full_path, citations)
            warnings.extend(render_warnings)
        elif request.format == "docx":
            _, render_warnings = self.docx_renderer.render_to_file(report, sections, full_path, citations)
            warnings.extend(render_warnings)
        elif request.format == "json":
            payload = {
                "report": report.model_dump(mode="json"),
                "sections": [s.model_dump(mode="json") for s in sections],
                "citations": citations or [],
            }
            full_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        else:  # pragma: no cover - guarded by Literal
            raise ValueError(f"unsupported export format {request.format}")

        record = ReportExportRecord(
            export_id=new_report_export_id(),
            report_id=report.report_id,
            format=request.format,
            file_uri=f"local://{rel_path.as_posix()}",
            file_size_bytes=full_path.stat().st_size if full_path.exists() else None,
            content_type=_content_type_for(request.format),
            created_at=_utcnow_naive(),
            warnings=warnings,
        )
        record = self.export_repo.create(record)

        report.export_ids = list(report.export_ids) + [record.export_id]
        if report.status == "approved":
            report.status = "exported"
        report.updated_at = _utcnow_naive()
        self.report_repo.update(report)

        return record
