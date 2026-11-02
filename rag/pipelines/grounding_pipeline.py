from __future__ import annotations

from db.repositories.citation_repository import CitationRepository
from db.repositories.claim_verification_repository import ClaimVerificationRepository
from rag.grounding.citation_manager import CitationManager
from rag.grounding.claim_verifier import ClaimVerifier
from schemas.citation_schema import CitationRecord
from schemas.claim_verification_schema import ClaimVerificationResult
from schemas.rag_claim_schema import RAGClaim


class GroundingPipeline:
    """阶段六:为 RAGClaim 生成 CitationRecord 并验证支持度。

    立场(规划 14 / 18.5 节):
    - 每条要写进报告的 claim 都会经过本流水线: 先创建 citation_records,
      再通过 ClaimVerifier 给出 supported / partially_supported / unsupported
      等状态;
    - 阶段六规划 22.4 节强调没有来源的 claim 不能进入正式报告;
      本类不直接负责 reject,只把状态写库,由 ReportAgent / ReportValidator 决定。
    """

    def __init__(
        self,
        citation_manager: CitationManager,
        claim_verifier: ClaimVerifier | None = None,
        citation_repo: CitationRepository | None = None,
        verification_repo: ClaimVerificationRepository | None = None,
        chunk_repo=None,
    ) -> None:
        self.citation_manager = citation_manager
        self.claim_verifier = claim_verifier or ClaimVerifier()
        self.citation_repo = citation_repo
        self.verification_repo = verification_repo
        self.chunk_repo = chunk_repo or citation_manager.chunk_repo

    def ground(
        self,
        claim: RAGClaim,
        citation_context: str | None = None,
    ) -> tuple[list[CitationRecord], ClaimVerificationResult]:
        citations = self.citation_manager.build_for_claim(claim, citation_context=citation_context)
        if self.citation_repo is not None:
            citations = [self.citation_repo.create(c) for c in citations]

        source_texts = self._collect_source_texts(claim)
        verification = self.claim_verifier.verify(
            claim_text=claim.claim_text,
            source_texts=source_texts,
            rag_claim_id=claim.rag_claim_id,
            source_ids=list(claim.source_chunk_ids) + list(claim.source_card_ids),
        )
        if self.verification_repo is not None:
            verification = self.verification_repo.create(verification)
        return citations, verification

    def _collect_source_texts(self, claim: RAGClaim) -> list[str]:
        if self.chunk_repo is None:
            return []
        out: list[str] = []
        for chunk_id in claim.source_chunk_ids or []:
            chunk = self.chunk_repo.get(chunk_id)
            if chunk is not None:
                out.append(chunk.text)
        return out
