from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_rag_claim_id
from rag.grounding.applicability_checker import ApplicabilityChecker
from schemas.rag_claim_schema import RAGClaim
from schemas.retrieval_schema import RetrievalResult, RetrievedItem


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ClaimBuilder:
    """把 RetrievalResult 转换成 RAGClaim。

    立场(对应阶段六规划 14.1 节):
    - 阶段 6 默认是 *确定性* 投影,不引入 LLM,以保证 ``claim_text`` 不超出来源;
    - 后续若接入 LLM 改写,接口保持一致,核心约束仍然是"claim 永远不能超过 source";
    - 每条 claim 必须挂 source_chunk_ids 或 source_card_ids,否则会被 verifier 标为
      ``insufficient_context`` 并禁止入正式报告。

    参数:
    - ``applicability_checker``: 检查检索条目是否真的适用于当前 session
      (匹配 asset/工况/method/signal_type/fault_type),不匹配会自动降分;
    - ``max_text_len``        : 截断 claim_text,避免长摘要冲淡 prompt。
    """

    def __init__(self, applicability_checker: ApplicabilityChecker | None = None, max_text_len: int = 360) -> None:
        self.applicability_checker = applicability_checker or ApplicabilityChecker()
        self.max_text_len = max_text_len

    def build_method_applicability_claims(
        self,
        retrieval_result: RetrievalResult,
        method_name: str,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> list[RAGClaim]:
        return [
            self._build_claim(
                item,
                claim_type="method_applicability",
                session_context=session_context,
                method_name=method_name,
                related_skill_names=[method_name],
                agent_run_id=agent_run_id,
                agent_step_id=agent_step_id,
            )
            for item in retrieval_result.items
        ]

    def build_evidence_interpretation_claims(
        self,
        retrieval_result: RetrievalResult,
        evidence_id: str,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> list[RAGClaim]:
        return [
            self._build_claim(
                item,
                claim_type="evidence_interpretation",
                session_context=session_context,
                related_evidence_ids=[evidence_id],
                agent_run_id=agent_run_id,
                agent_step_id=agent_step_id,
            )
            for item in retrieval_result.items
        ]

    def build_limitation_claims(
        self,
        retrieval_result: RetrievalResult,
        method_name: str | None,
        evidence_type: str | None,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> list[RAGClaim]:
        related_skills = [method_name] if method_name else []
        return [
            self._build_claim(
                item,
                claim_type="method_limitation",
                session_context=session_context,
                method_name=method_name,
                related_skill_names=related_skills,
                limitations_seed=[evidence_type] if evidence_type else [],
                agent_run_id=agent_run_id,
                agent_step_id=agent_step_id,
            )
            for item in retrieval_result.items
        ]

    def build_failure_feature_claims(
        self,
        retrieval_result: RetrievalResult,
        fault_type: str,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> list[RAGClaim]:
        return [
            self._build_claim(
                item,
                claim_type="failure_feature",
                session_context=session_context,
                related_hypothesis_ids=[fault_type],
                agent_run_id=agent_run_id,
                agent_step_id=agent_step_id,
            )
            for item in retrieval_result.items
        ]

    def build_case_similarity_claims(
        self,
        retrieval_result: RetrievalResult,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> list[RAGClaim]:
        return [
            self._build_claim(
                item,
                claim_type="case_similarity",
                session_context=session_context,
                agent_run_id=agent_run_id,
                agent_step_id=agent_step_id,
            )
            for item in retrieval_result.items
        ]

    def build_citation_claims(
        self,
        retrieval_result: RetrievalResult,
        original_claim_text: str,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> list[RAGClaim]:
        out: list[RAGClaim] = []
        for item in retrieval_result.items:
            base = self._build_claim(
                item,
                claim_type="report_citation",
                session_context=session_context,
                agent_run_id=agent_run_id,
                agent_step_id=agent_step_id,
            )
            base = base.model_copy(update={"claim_text": self._truncate(original_claim_text)})
            out.append(base)
        return out

    def _build_claim(
        self,
        item: RetrievedItem,
        *,
        claim_type: str,
        session_context: dict,
        method_name: str | None = None,
        related_skill_names: list[str] | None = None,
        related_evidence_ids: list[str] | None = None,
        related_hypothesis_ids: list[str] | None = None,
        limitations_seed: list[str] | None = None,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> RAGClaim:
        applicability = self.applicability_checker.assess(item, session_context, method_name)
        text = self._truncate(item.text)
        return RAGClaim(
            rag_claim_id=new_rag_claim_id(),
            session_id=session_context.get("session_id") if isinstance(session_context, dict) else None,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
            claim_type=claim_type,  # type: ignore[arg-type]
            claim_text=text,
            source_document_ids=[item.document_id] if item.document_id else [],
            source_chunk_ids=[item.chunk_id] if item.chunk_id else [],
            source_card_ids=[item.card_id] if item.card_id else [],
            related_evidence_ids=list(related_evidence_ids or []),
            related_hypothesis_ids=list(related_hypothesis_ids or []),
            related_skill_names=list(related_skill_names or []),
            applicability=applicability,
            confidence=min(1.0, max(0.0, item.final_score)),
            limitations=list(limitations_seed or []),
            created_at=utcnow_naive(),
        )

    def _truncate(self, text: str | None) -> str:
        if not text:
            return ""
        text = " ".join(text.split())
        if len(text) <= self.max_text_len:
            return text
        return text[: self.max_text_len].rstrip() + "..."
