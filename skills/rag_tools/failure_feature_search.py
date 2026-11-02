"""skill ``failure_feature_search``: 通过 NotebookLM 检索故障特征文献。

立场:
- 包装 ``NotebookLMChatSkill``, purpose=failure_feature;
- 用于 hypothesis 含糊 / sideband 多 candidate 都 fit 时找文献区分;
- does_not_prove 必含 fault_severity (特征匹配 ≠ 严重程度).
"""
from __future__ import annotations

from schemas.skill_schema import SkillActionCard
from skills.rag_tools._notebooklm_chat_base import NotebookLMChatSkill


class FailureFeatureSearchSkill(NotebookLMChatSkill):
    _default_purpose = "failure_feature"

    action_card = SkillActionCard(
        name="failure_feature_search",
        description="Search literature for fault-feature signatures via NotebookLM chat.",
        diagnostic_intents=["disambiguate_fault_signatures", "ground_signature_pattern"],
        evidence_targets=["rag_grounding"],
        required_inputs=["query"],
        contraindications=["notebooklm_disabled", "no_sources_bound"],
        outputs=["rag_claim", "citations"],
        does_not_prove=["fault_severity", "fault_progression_stage"],
        typical_failure_modes=["empty_rag_answer", "rag_error"],
        recommended_followups=["update_hypothesis", "case_based_retrieval"],
    )
