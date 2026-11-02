"""skill ``limitation_retriever``: 通过 NotebookLM 检索方法局限。

立场:
- purpose=limitation; 自动填充 evidence.limitations / report.limitations 段落;
- 当走到不常用 skill 或低 SNR 工况时调用最有价值.
"""
from __future__ import annotations

from schemas.skill_schema import SkillActionCard
from skills.rag_tools._notebooklm_chat_base import NotebookLMChatSkill


class LimitationRetrieverSkill(NotebookLMChatSkill):
    _default_purpose = "limitation"

    action_card = SkillActionCard(
        name="limitation_retriever",
        description="Retrieve documented limitations for a signal-processing method via NotebookLM chat.",
        diagnostic_intents=["enrich_method_limitations"],
        evidence_targets=["rag_grounding"],
        required_inputs=["query"],
        contraindications=["notebooklm_disabled", "no_sources_bound"],
        outputs=["rag_claim", "citations"],
        does_not_prove=["fault_diagnosis_correctness"],
        typical_failure_modes=["empty_rag_answer", "rag_error"],
        recommended_followups=["report_export"],
    )
