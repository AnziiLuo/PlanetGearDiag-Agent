"""阶段 4：RAG 路由（``/rag``）。

立场：
- 文档检索 / chunk 检索 / rerank；
- 路由聚合：retrieval + rerank + RAG context summarization；
- 阶段 4 之前为占位实现，阶段 4 接入真实索引。

阶段 5 PR 5.1：search / method-applicability / failure-feature / formula /
case-retrieval / limitation / ground-claim 等 7 个 POST 端点通过 ``@audit`` 装饰器
写 ``audit_logs``。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app._audit_decorator import audit
from app.dependencies import db_dep
from rag.backends.base import RAGBackendError
from rag.factory import RAGFactory
from rag.retrieval.query_builder import RAGQueryBuilder

router = APIRouter(prefix="/api/rag", tags=["rag"])


class RAGSearchRequest(BaseModel):
    purpose: str
    query_text: str
    session_context: dict | None = None
    top_k: int = 8
    session_id: str | None = None
    agent_run_id: str | None = None
    agent_step_id: str | None = None


class MethodApplicabilityRequest(BaseModel):
    session_id: str
    method_name: str
    diagnostic_question: str
    asset_context: dict = {}
    quality_state: dict = {}
    agent_run_id: str | None = None
    agent_step_id: str | None = None


class FailureFeatureRequest(BaseModel):
    session_id: str
    fault_type: str
    current_evidence_types: list[str] = []
    asset_type: str = "planetary_gearbox"
    agent_run_id: str | None = None


class FormulaRequest(BaseModel):
    formula_name: str | None = None
    asset_type: str = "planetary_gearbox"
    top_k: int = 5


class CaseRetrievalRequest(BaseModel):
    session_id: str
    current_features: list[str]
    operating_condition: str | None = None
    top_k: int = 5


class LimitationRequest(BaseModel):
    session_id: str
    method_name: str | None = None
    evidence_type: str | None = None
    agent_run_id: str | None = None


class GroundClaimRequest(BaseModel):
    session_id: str
    claim_text: str
    claim_type: str = "report_citation"
    top_k: int = 10


@router.post("/search")
@audit("rag_search", payload_keys=["session_id"])
def rag_search(payload: RAGSearchRequest, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    try:
        result = factory.retrieval_pipeline.run(
            purpose=payload.purpose,
            query_text=payload.query_text,
            session_context=payload.session_context,
            top_k=payload.top_k,
            session_id=payload.session_id,
            agent_run_id=payload.agent_run_id,
            agent_step_id=payload.agent_step_id,
        )
    except RAGBackendError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "query_id": result.query_id,
        "backend": factory.backend_name,
        "items": [it.model_dump() for it in result.items],
        "warnings": result.warnings,
    }


@router.post("/method-applicability")
@audit("rag_method_applicability", payload_keys=["session_id"])
def method_applicability(payload: MethodApplicabilityRequest, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    builder = RAGQueryBuilder()
    query_text = builder.build_method_applicability_query(
        method_name=payload.method_name,
        asset_context=payload.asset_context,
        quality_state=payload.quality_state,
        diagnostic_question=payload.diagnostic_question,
    )
    session_context = {
        "session_id": payload.session_id,
        "asset_type": payload.asset_context.get("asset_type"),
        "selected_skill_name": payload.method_name,
        "quality_state": payload.quality_state,
    }
    try:
        claims = factory.answer_pipeline.answer_for_method_applicability(
            method_name=payload.method_name,
            query_text=query_text,
            session_context=session_context,
            agent_run_id=payload.agent_run_id,
            agent_step_id=payload.agent_step_id,
        )
    except RAGBackendError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    score = max((c.applicability.applicability_score for c in claims if c.applicability), default=0.0)
    return {
        "backend": factory.backend_name,
        "rag_claims": [c.model_dump(mode="json") for c in claims],
        "applicability_score": score,
        "limitations": [lim for c in claims for lim in (c.limitations or [])],
    }


@router.post("/failure-feature")
@audit("rag_failure_feature", payload_keys=["session_id"])
def failure_feature(payload: FailureFeatureRequest, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    builder = RAGQueryBuilder()
    query_text = builder.build_failure_feature_query(payload.fault_type, payload.current_evidence_types)
    session_context = {
        "session_id": payload.session_id,
        "asset_type": payload.asset_type,
        "focused_fault_type": payload.fault_type,
    }
    try:
        claims = factory.answer_pipeline.answer_for_failure_feature(
            fault_type=payload.fault_type,
            query_text=query_text,
            session_context=session_context,
            agent_run_id=payload.agent_run_id,
        )
    except RAGBackendError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"backend": factory.backend_name, "rag_claims": [c.model_dump(mode="json") for c in claims]}


@router.post("/formula")
@audit("rag_formula")
def formula(payload: FormulaRequest, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    from rag.retrieval.formula_retriever import FormulaRetriever
    items = FormulaRetriever(factory.card_repo).retrieve(
        formula_name=payload.formula_name,
        asset_type=payload.asset_type,
        top_k=payload.top_k,
    )
    return {"formula_cards": [it.metadata for it in items]}


@router.post("/case-retrieval")
@audit("rag_case_retrieval", payload_keys=["session_id"])
def case_retrieval(payload: CaseRetrievalRequest, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    from rag.retrieval.case_retriever import CaseRetriever
    items = CaseRetriever(factory.card_repo).retrieve(
        current_features=payload.current_features,
        operating_condition=payload.operating_condition,
        top_k=payload.top_k,
    )
    return {
        "similar_cases": [
            {**it.metadata, "similarity_score": it.final_score} for it in items
        ]
    }


@router.post("/limitation")
@audit("rag_limitation", payload_keys=["session_id"])
def limitation(payload: LimitationRequest, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    builder = RAGQueryBuilder()
    query_text = builder.build_limitation_query(payload.method_name, payload.evidence_type)
    session_context = {
        "session_id": payload.session_id,
        "selected_skill_name": payload.method_name,
    }
    try:
        claims = factory.answer_pipeline.answer_for_limitation(
            method_name=payload.method_name,
            evidence_type=payload.evidence_type,
            query_text=query_text,
            session_context=session_context,
            agent_run_id=payload.agent_run_id,
        )
    except RAGBackendError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"backend": factory.backend_name, "rag_claims": [c.model_dump(mode="json") for c in claims]}


@router.post("/ground-claim")
@audit("rag_ground_claim", payload_keys=["session_id"])
def ground_claim(payload: GroundClaimRequest, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    builder = RAGQueryBuilder()
    query_text = builder.build_citation_grounding_query(payload.claim_text)
    try:
        result = factory.retrieval_pipeline.run(
            purpose="citation_grounding",
            query_text=query_text,
            session_context={"session_id": payload.session_id},
            top_k=payload.top_k,
            session_id=payload.session_id,
        )
    except RAGBackendError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    claims = factory.claim_builder.build_citation_claims(
        retrieval_result=result,
        original_claim_text=payload.claim_text,
        session_context={"session_id": payload.session_id},
    )
    if not claims:
        return {"backend": factory.backend_name, "grounded": False, "citations": [], "verification": None}
    persisted = factory.rag_claim_repo.create_many(claims)
    citations, verification = factory.grounding_pipeline.ground(persisted[0])
    return {
        "backend": factory.backend_name,
        "grounded": verification.status in {"supported", "partially_supported"},
        "citations": [c.model_dump(mode="json") for c in citations],
        "verification": verification.model_dump(mode="json"),
    }
