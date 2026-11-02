from __future__ import annotations

from typing import Any

from db.repositories.evidence_graph_repository import EvidenceGraphRepository  # type: ignore
from schemas.rag_claim_schema import RAGClaim


class EvidenceClaimLinker:
    """阶段六:把 RAGClaim 注入 EvidenceGraph 的 *literature_claim* 节点。

    立场(规划 2.3 / 14 节):
    - 每条 RAGClaim 都会以一个新节点形式接入 evidence_graph_edges;
    - 关系类型按 claim_type 区分:
      * method_limitation / alternative_explanation → ``limits``
      * method_applicability                       → ``supports_method``
      * 其他 (evidence_interpretation 等)           → ``grounded_by``
    - ``weight=claim.confidence`` 让 Critic / ConfidenceCalibrator 能用同一权重模型;
    - 单条边写库失败不阻塞主流程,只跳过该条 claim。
    """

    def __init__(self, graph_repo: Any | None = None) -> None:
        self.graph_repo = graph_repo

    def link(self, evidence_id: str, claims: list[RAGClaim], session_id: str | None = None) -> int:
        if self.graph_repo is None:
            return 0
        added = 0
        for claim in claims:
            relation = self._relation_for_claim(claim)
            try:
                self.graph_repo.add_edge(
                    session_id=session_id or claim.session_id or "",
                    source_type="evidence",
                    source_id=evidence_id,
                    target_type="literature_claim",
                    target_id=claim.rag_claim_id,
                    relation=relation,
                    weight=float(claim.confidence or 0.0),
                    rationale=claim.claim_text[:280],
                )
                added += 1
            except Exception:
                continue
        return added

    @staticmethod
    def _relation_for_claim(claim: RAGClaim) -> str:
        if claim.claim_type in {"method_limitation", "alternative_explanation"}:
            return "limits"
        if claim.claim_type == "method_applicability":
            return "supports_method"
        return "grounded_by"
