from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


ExportFormat = Literal["markdown", "html", "pdf", "docx", "json"]


class ReportExportRequest(BaseModel):
    report_id: str
    format: ExportFormat
    include_appendix: bool = True
    include_artifacts: bool = True
    include_citations: bool = True
    # 修法六.1: 显式逃生门 —— 存在阻断级验证问题时仍导出（文件带"验证未通过"横幅并留痕）。
    force: bool = False


class ReportExportRecord(BaseModel):
    export_id: str
    report_id: str
    format: ExportFormat

    file_uri: str
    file_size_bytes: int | None = None
    content_type: str

    created_at: datetime
    warnings: list[str] = []
