from __future__ import annotations

from typing import Any

from schemas.rag_claim_schema import RAGClaim


class HypothesisClaimLinker:
    """阶段六:把 RAGClaim 与 hypothesis 通过 EvidenceGraph 串联。

    阶段六规划 16.2 节强调,Critic / Planner 调用 RAGAgent 后,
    应当把 limitation_claim 与对应 hypothesis 形成 ``limits`` 边,
    把 case_similarity / method_applicability claim 形成 ``supports`` 边,
    供阶段 7 报告生成与 ConfidenceCalibrator 调整置信度。

    单条边写库失败不阻塞主流程。
    """

    def __init__(self, graph_repo: Any | None = None) -> None:
        self.graph_repo = graph_repo

    def link(self, hypothesis_id: str, claims: list[RAGClaim], session_id: str | None = None) -> int:
        if self.graph_repo is None:
            return 0
        added = 0
        for claim in claims:
            relation = "limits" if claim.claim_type in {"method_limitation", "alternative_explanation"} else "supports"
            try:
                self.graph_repo.add_edge(
                    session_id=session_id or claim.session_id or "",
                    source_type="literature_claim",
                    source_id=claim.rag_claim_id,
                    target_type="hypothesis",
                    target_id=hypothesis_id,
                    relation=relation,
                    weight=float(claim.confidence or 0.0),
                    rationale=claim.claim_text[:280],
                )
                added += 1
            except Exception:
                continue
        return added
