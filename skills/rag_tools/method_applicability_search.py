"""skill ``method_applicability_search``: 通过 NotebookLM 检索方法适用性。

立场:
- purpose=method_applicability; 走到 MCKD / cyclic_autocorrelation 等不常用 skill 时
  用文献佐证当前工况是否合适;
- 输出帮助 ToolSelectionAgent / 直接模式 (CLAUDE.md) 决策.
"""
from __future__ import annotations

from schemas.skill_schema import SkillActionCard
from skills.rag_tools._notebooklm_chat_base import NotebookLMChatSkill


class MethodApplicabilitySearchSkill(NotebookLMChatSkill):
    _default_purpose = "method_applicability"

    action_card = SkillActionCard(
        name="method_applicability_search",
        description="Check method applicability to current operating condition via NotebookLM chat.",
        diagnostic_intents=["validate_method_choice", "warn_about_inapplicable_method"],
        evidence_targets=["rag_grounding"],
        required_inputs=["query"],
        contraindications=["notebooklm_disabled", "no_sources_bound"],
        outputs=["rag_claim", "citations"],
        does_not_prove=["method_optimality"],
        typical_failure_modes=["empty_rag_answer", "rag_error"],
        recommended_followups=["limitation_retriever"],
    )
