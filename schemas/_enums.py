"""阶段三 PR 3.9: 共享枚举集中。

把跨 schema 重复定义的 ``Literal`` 枚举集中到本文件,被各个 schema 文件 from-import,
避免后续新增同主题枚举时三处都改。

收敛清单(初版):
- ``RunStatus``         : 合并 ``EvaluationRunStatus`` / ``AgentRunStatus`` 两套 5 档枚举
- ``RAGPurpose``        : 合并 ``RAGAgentStepType`` / ``RetrievalPurpose`` / ``RAGClaimType``
                          三套同主题枚举(取并集,涵盖 method_applicability /
                          failure_feature / formula / case_similarity / limitation /
                          citation_grounding / evidence_interpretation /
                          claim_verification / general / general_literature /
                          critic_support / method_limitation / alternative_explanation /
                          report_citation)
- ``ReportStatus``      : 报告状态(8 档)
- ``SessionStatus``     : session 状态(4 档)
- ``HypothesisConfidenceLevel``: 假设置信(3 档,与 hypothesis_validation/confidence_calibrator 对齐)
- ``CritiqueSeverity``  : 反证严重等级(3 档)

设计要点
--------
1. 每个 ``Literal`` 都 docstring 注明语义与上游来源,确保旧的 ``Literal[...]``
   定义可平替为 ``from schemas._enums import X``。
2. 不引入新值,与现有 schema 字面量一一对应。
3. 升级新值时只改本文件,不分散到各 schema。
"""
from __future__ import annotations

from typing import Literal


# ---- 运行状态(评测 + Agent run 共用) ----
RunStatus = Literal[
    "created",
    "running",
    "completed",
    "failed",
    "stopped",
]


# ---- 假设置信(3 档) ----
HypothesisConfidenceLevel = Literal["high", "medium", "low"]


# ---- 反证严重等级(3 档) ----
CritiqueSeverity = Literal["low", "medium", "high"]


# ---- RAG 用途(并集,涵盖 step / retrieval / claim 三套) ----
RAGPurpose = Literal[
    "method_applicability",
    "method_limitation",
    "failure_feature",
    "formula",
    "case_similarity",
    "limitation",
    "citation_grounding",
    "claim_verification",
    "evidence_interpretation",
    "alternative_explanation",
    "report_citation",
    "general",
    "general_literature",
    "critic_support",
]


# ---- 报告状态(8 档) ----
ReportStatus = Literal[
    "draft",
    "validation_failed",
    "pending_review",
    "revision_requested",
    "rejected",
    "approved",
    "finalized",
    "exported",
    "archived",
]


# ---- 会话状态(4 档) ----
SessionStatus = Literal["created", "running", "completed", "failed"]


# ---- 报告语种 ----
ReportLanguage = Literal["zh", "en"]


# ---- 报告类型 ----
ReportType = Literal[
    "default_diagnosis_report",
    "short_summary_report",
    "expert_review_report",
    "maintenance_support_report",
    "research_appendix_report",
]


__all__ = [
    "RunStatus",
    "HypothesisConfidenceLevel",
    "CritiqueSeverity",
    "RAGPurpose",
    "ReportStatus",
    "SessionStatus",
    "ReportLanguage",
    "ReportType",
]
