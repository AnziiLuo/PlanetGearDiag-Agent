from __future__ import annotations

from db.repositories.rag_claim_repository import RAGClaimRepository
from rag.grounding.claim_builder import ClaimBuilder
from rag.retrieval.retrieval_pipeline import RetrievalPipeline
from schemas.rag_claim_schema import RAGClaim


class RAGAnswerPipeline:
    """阶段六:把 retrieval + claim building 串成一次调用。

    立场(规划 14 节):
    - RAGAgent 不直接接 retrieval / claim builder,统一通过本流水线;
    - 当传入 ``rag_claim_repo`` 时会把 RAGClaim 持久化,
      没有 repo 时只在内存返回(便于单元测试);
    - 所有 purpose 的 query 已经在 RAGAgent 一侧由 RAGQueryBuilder 构造好,
      本类不再二次拼接。
    """

    def __init__(
        self,
        retrieval_pipeline: RetrievalPipeline,
        claim_builder: ClaimBuilder | None = None,
        rag_claim_repo: RAGClaimRepository | None = None,
    ) -> None:
        self.retrieval_pipeline = retrieval_pipeline
        self.claim_builder = claim_builder or ClaimBuilder()
        self.rag_claim_repo = rag_claim_repo

    def answer_for_method_applicability(
        self,
        method_name: str,
        query_text: str,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
        top_k: int = 8,
    ) -> list[RAGClaim]:
        result = self.retrieval_pipeline.run(
            purpose="method_applicability",
            query_text=query_text,
            session_context=session_context,
            top_k=top_k,
            session_id=session_context.get("session_id"),
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )
        claims = self.claim_builder.build_method_applicability_claims(
            retrieval_result=result,
            method_name=method_name,
            session_context=session_context,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )
        return self._persist(claims)

    def answer_for_evidence_interpretation(
        self,
        evidence_id: str,
        query_text: str,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
        top_k: int = 8,
    ) -> list[RAGClaim]:
        result = self.retrieval_pipeline.run(
            purpose="evidence_interpretation",
            query_text=query_text,
            session_context=session_context,
            top_k=top_k,
            session_id=session_context.get("session_id"),
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )
        claims = self.claim_builder.build_evidence_interpretation_claims(
            retrieval_result=result,
            evidence_id=evidence_id,
            session_context=session_context,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )
        return self._persist(claims)

    def answer_for_limitation(
        self,
        method_name: str | None,
        evidence_type: str | None,
        query_text: str,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
        top_k: int = 8,
    ) -> list[RAGClaim]:
        result = self.retrieval_pipeline.run(
            purpose="limitation",
            query_text=query_text,
            session_context=session_context,
            top_k=top_k,
            session_id=session_context.get("session_id"),
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )
        claims = self.claim_builder.build_limitation_claims(
            retrieval_result=result,
            method_name=method_name,
            evidence_type=evidence_type,
            session_context=session_context,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )
        return self._persist(claims)

    def answer_for_failure_feature(
        self,
        fault_type: str,
        query_text: str,
        session_context: dict,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
        top_k: int = 8,
    ) -> list[RAGClaim]:
        result = self.retrieval_pipeline.run(
            purpose="failure_feature",
            query_text=query_text,
            session_context=session_context,
            top_k=top_k,
            session_id=session_context.get("session_id"),
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )
        claims = self.claim_builder.build_failure_feature_claims(
            retrieval_result=result,
            fault_type=fault_type,
            session_context=session_context,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )
        return self._persist(claims)

    def _persist(self, claims: list[RAGClaim]) -> list[RAGClaim]:
        if not claims:
            return claims
        if self.rag_claim_repo is not None:
            return self.rag_claim_repo.create_many(claims)
        return claims
