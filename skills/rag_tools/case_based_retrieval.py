"""skill ``case_based_retrieval``: 通过 NotebookLM 检索类似案例。

立场:
- 包装 ``NotebookLMChatSkill`` 基类, purpose=case_similarity;
- 写入 notebooklm_chats / rag_claims (claim_type=case_similarity) / citations,
  让 ReportContextBuilder 能拉到 case grounding;
- 不蕴含 "本案与历史案例完全等同" — does_not_prove 显式列 case_identicality.

阶段 3 早期版本是 dataclass 占位调本地知识卡 BM25, 不调 notebooklm; 直接模式
(CLAUDE.md) 用 skill_cli 拿不到, 现统一替换为 BaseSkill 走 NotebookLM chat.
"""
from __future__ import annotations

from schemas.skill_schema import SkillActionCard
from skills.rag_tools._notebooklm_chat_base import NotebookLMChatSkill


class CaseBasedRetrievalSkill(NotebookLMChatSkill):
    _default_purpose = "case_similarity"

    action_card = SkillActionCard(
        name="case_based_retrieval",
        description="Retrieve similar planetary-gearbox fault cases via NotebookLM chat.",
        diagnostic_intents=["compare_to_historical_cases", "ground_hypothesis_with_literature"],
        evidence_targets=["rag_grounding"],
        required_inputs=["query"],
        contraindications=["notebooklm_disabled", "no_sources_bound"],
        outputs=["rag_claim", "citations"],
        does_not_prove=["case_identicality", "fault_severity"],
        typical_failure_modes=["empty_rag_answer", "rag_error"],
        recommended_followups=["update_hypothesis", "report_export"],
    )
