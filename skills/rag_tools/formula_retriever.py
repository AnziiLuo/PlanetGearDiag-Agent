"""skill ``formula_retriever``: 通过 NotebookLM 检索经典公式 / 引用。

立场:
- purpose=formula; 用于报告需要引经典公式 (Willis, GMF, BPFO 等) 时;
- 不替代本地 ``rag/retrieval/formula_retriever.py`` (HTTP /api/rag/formula 仍走本地);
- 命名一致是为了让 CLAUDE.md §8.5 文档里的 skill name 能直接用 skill_cli 调.
"""
from __future__ import annotations

from schemas.skill_schema import SkillActionCard
from skills.rag_tools._notebooklm_chat_base import NotebookLMChatSkill


class FormulaRetrieverSkill(NotebookLMChatSkill):
    _default_purpose = "formula"

    action_card = SkillActionCard(
        name="formula_retriever",
        description="Retrieve canonical formulas and their citations via NotebookLM chat.",
        diagnostic_intents=["cite_formula_in_report"],
        evidence_targets=["rag_grounding"],
        required_inputs=["query"],
        contraindications=["notebooklm_disabled", "no_sources_bound"],
        outputs=["rag_claim", "citations"],
        does_not_prove=["formula_applicability_to_current_case"],
        typical_failure_modes=["empty_rag_answer", "rag_error"],
        recommended_followups=["report_export"],
    )
