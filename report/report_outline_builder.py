from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from core.ids import new_report_section_id
from schemas.report_section_schema import ReportSection


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


SECTION_TITLES_ZH: dict[str, str] = {
    "executive_summary": "执行摘要",
    "task_and_data": "任务与数据说明",
    "asset_and_context": "设备与构型信息",
    "data_quality": "数据质量评估",
    "theoretical_reference": "理论频率与阶次参照",
    "analysis_process": "分析过程与工具轨迹",
    "reasoning_timeline": "诊断思路时间线",
    "key_evidence": "关键证据",
    "hypothesis_assessment": "候选故障假设评估",
    "hypothesis_evidence_matrix": "假设-证据矩阵（按假设纵切）",
    "critique_and_alternatives": "反证、局限与替代解释",
    "knowledge_grounding": "文献与案例依据",
    "conclusion": "诊断结论",
    "recommendations": "建议",
    "limitations": "局限性",
    "appendix_tool_trace": "附录 A：工具调用轨迹",
    "appendix_peak_tables": "附录 B：峰值表",
    "appendix_artifacts": "附录 C：图谱与文件",
    "appendix_citations": "附录 D：引用来源",
}

SECTION_TITLES_EN: dict[str, str] = {
    "executive_summary": "Executive Summary",
    "task_and_data": "Task and Data",
    "asset_and_context": "Asset and Context",
    "data_quality": "Data Quality Assessment",
    "theoretical_reference": "Theoretical Reference",
    "analysis_process": "Analysis Process",
    "reasoning_timeline": "Reasoning Timeline",
    "key_evidence": "Key Evidence",
    "hypothesis_assessment": "Hypothesis Assessment",
    "hypothesis_evidence_matrix": "Hypothesis-Evidence Matrix",
    "critique_and_alternatives": "Critique and Alternatives",
    "knowledge_grounding": "Knowledge Grounding",
    "conclusion": "Conclusion",
    "recommendations": "Recommendations",
    "limitations": "Limitations",
    "appendix_tool_trace": "Appendix A: Tool Trace",
    "appendix_peak_tables": "Appendix B: Peak Tables",
    "appendix_artifacts": "Appendix C: Artifacts",
    "appendix_citations": "Appendix D: Citations",
}


def load_template_config(path: str | Path = "configs/report_templates.yaml") -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


class ReportOutlineBuilder:
    def __init__(self, template_config: dict[str, Any] | None = None) -> None:
        self.template_config = template_config or load_template_config()

    def build_outline(
        self,
        report_id: str,
        report_type: str,
        language: str = "zh",
        include_appendix: bool = True,
    ) -> list[ReportSection]:
        templates = self.template_config.get("templates", {})
        template = templates.get(report_type)
        if template is None:
            template = templates.get("default_diagnosis_report")
        if template is None:
            raise ValueError(
                f"report template '{report_type}' not found and no default available"
            )

        section_types: list[str] = list(template.get("sections", []))
        if not include_appendix:
            section_types = [s for s in section_types if not s.startswith("appendix_")]

        now = _utcnow_naive()
        sections: list[ReportSection] = []
        for idx, section_type in enumerate(section_types):
            sections.append(
                ReportSection(
                    section_id=new_report_section_id(),
                    report_id=report_id,
                    section_type=section_type,
                    title=self._section_title(section_type, language),
                    order_index=idx,
                    content_markdown="",
                    content_json={},
                    created_at=now,
                )
            )
        return sections

    @staticmethod
    def _section_title(section_type: str, language: str) -> str:
        if language == "en":
            return SECTION_TITLES_EN.get(section_type, section_type)
        return SECTION_TITLES_ZH.get(section_type, section_type)
