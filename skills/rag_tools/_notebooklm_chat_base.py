"""把 NotebookLM ``send_chat`` 包成 BaseSkill 的共用基类。

立场:
- ``skills/rag_tools/`` 下原先 5 个 dataclass 占位实现不被任何 registry 使用,
  也不调 notebooklm_client; 直接模式 (CLAUDE.md) 想跑 RAG 时无 skill 可用。
- 本基类把 ``agents/agentic_controller.py:_tool_query_rag`` 的核心逻辑抽出来,
  让 5 个 RAG skill 通过 ``SignalAgent.run_skill`` 走 SkillRegistry, 同时复用
  PoC 模式已经打通的 backend / chat_repo / rag_claim_repo / citation_repo.

run() 行为:
1. 从 ``context.repositories['rag_factory']`` 拿 ``RAGFactory``;
2. 经 backend 拿 ``NotebookLMClient`` / ``NotebookManager`` / ``SourceMapper``;
3. ensure_notebook(session_id) → send_chat(notebook_id, query, []) → AnswerParser.parse;
4. 写 ``notebooklm_chats`` 表 (审计) + ``rag_claims`` (含 purpose) + ``citations``;
5. 返回一条 ``EvidenceObject(evidence_type='rag_chat')`` 让 SignalAgent 落证据。

不做的事:
- 不更新 hypothesis 评分 (RAG 是 grounding, 不是评分依据; ``supports`` 留空即可);
- 不抛异常 (失败转 evidence.quality_flags=['rag_disabled' / 'rag_error']),
  因为 SignalAgent.run_skill 把异常一律 mark_failed, 会让 RAG 看起来是 hard error.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from core.ids import (
    new_citation_id,
    new_evidence_id,
    new_notebooklm_chat_id,
    new_rag_claim_id,
)
from rag.backends.notebooklm.answer_parser import AnswerParser
from schemas.citation_schema import CitationRecord
from schemas.evidence_schema import EvidenceObject
from schemas.notebooklm_schema import NotebookLMChat
from schemas.rag_claim_schema import RAGClaim
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult

_LOG = logging.getLogger(__name__)

# 与 schemas/_enums.py:RAGPurpose 对齐
_VALID_PURPOSES = {
    "method_applicability", "method_limitation", "failure_feature",
    "formula", "case_similarity", "limitation", "citation_grounding",
    "claim_verification", "evidence_interpretation",
    "alternative_explanation", "report_citation",
    "general", "general_literature", "critic_support",
}


class NotebookLMChatSkill(BaseSkill):
    """5 个 RAG skill 的共用基类。

    子类只需提供 class-level ``action_card`` 和 ``_default_purpose`` (RAGPurpose).
    """

    _default_purpose: str = "general"

    # ------------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------------
    def run(
        self,
        context: SkillExecutionContext,
        parameters: dict[str, object],
    ) -> SkillResult:
        query = self._extract_query(parameters)
        if not query:
            return self._empty_result(
                context,
                status="validation_error",
                error="missing 'query' (or 'question') parameter",
                quality_flag="rag_validation_error",
            )

        purpose = self._resolve_purpose(parameters)
        related_evidence_ids = self._extract_id_list(parameters, "related_evidence_ids")
        related_hypothesis_ids = self._extract_id_list(parameters, "related_hypothesis_ids")

        rag_factory = context.repositories.get("rag_factory")
        if rag_factory is None:
            return self._empty_result(
                context,
                status="rag_disabled",
                error="rag_factory not in context.repositories — NotebookLM backend unavailable",
                quality_flag="rag_disabled",
            )
        backend = getattr(rag_factory, "backend", None)
        client = getattr(backend, "client", None) if backend is not None else None
        notebook_manager = getattr(backend, "notebook_manager", None) if backend is not None else None
        if client is None or notebook_manager is None:
            return self._empty_result(
                context,
                status="rag_disabled",
                error="NotebookLM backend not configured (client or notebook_manager missing)",
                quality_flag="rag_disabled",
            )
        source_mapper = getattr(backend, "source_mapper", None)

        try:
            notebook = notebook_manager.ensure_notebook(session_id=context.session_id)
        except Exception as exc:  # noqa: BLE001
            return self._empty_result(
                context,
                status="rag_error",
                error=f"ensure_notebook failed: {exc}",
                quality_flag="rag_error",
                purpose=purpose,
                query=query,
            )
        notebook_id = notebook.notebook_id

        # G1 (PoC改进建议): send_chat 重试 (2 次退避) + 空答案视为失败 —— 实测四种故障形态
        # (空答案 / segfault / browser protocolTimeout / 正常) 此前全靠调用方肉眼分辨。
        chat_resp: dict | None = None
        answer_text = ""
        last_error: str | None = None
        for attempt, delay in enumerate((0.0, 2.0, 5.0)):
            if delay:
                time.sleep(delay)
            try:
                resp = client.send_chat(notebook_id, query, [])
            except Exception as exc:  # noqa: BLE001
                last_error = f"send_chat failed (attempt {attempt + 1}): {exc}"
                _LOG.warning(last_error)
                continue
            text = str(resp.get("text") or resp.get("answer") or "")
            if not text.strip():
                last_error = f"send_chat returned empty answer (attempt {attempt + 1})"
                _LOG.warning(last_error)
                continue
            chat_resp = resp
            answer_text = text
            break
        if chat_resp is None:
            # G2 (PoC改进建议): NotebookLM 连续失败 → 透明降级到本地 hybrid 检索
            # (RAGFactory 无论 backend.type 都装配了 local_retrieval_pipeline)。
            fallback = self._local_fallback_result(
                context,
                rag_factory,
                purpose=purpose,
                query=query,
                related_evidence_ids=related_evidence_ids,
                related_hypothesis_ids=related_hypothesis_ids,
                notebooklm_error=last_error or "send_chat failed after retries",
            )
            if fallback is not None:
                return fallback
            return self._empty_result(
                context,
                status="rag_error",
                error=last_error or "send_chat failed after retries",
                quality_flag="rag_unavailable",
                purpose=purpose,
                query=query,
            )

        thread_id = chat_resp.get("threadId") or chat_resp.get("thread_id")

        # AnswerParser 解 inline citations + pseudo-chunks (复用 PoC 路径).
        source_id_by_index = self._parse_source_index_map(chat_resp.get("citations"))
        document_id_by_source: dict[str, str] = {}
        if source_mapper is not None:
            try:
                bound = source_mapper.list_sources(notebook_id)
                document_id_by_source = {
                    s.source_id: s.document_id for s in bound if s.source_id and s.document_id
                }
            except Exception as exc:  # noqa: BLE001
                _LOG.warning("source_mapper.list_sources failed: %s", exc)

        try:
            parsed = AnswerParser().parse(
                answer_text=answer_text,
                source_id_by_index=source_id_by_index,
                notebook_id=notebook_id,
                document_id_by_source=document_id_by_source,
            )
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("AnswerParser.parse failed: %s", exc)
            parsed = None
        inline_citations = list(parsed.inline_citations) if parsed is not None else []
        pseudo_chunk_ids = (
            [c.chunk_id for c in parsed.pseudo_chunks] if parsed is not None else []
        )

        now = datetime.now(timezone.utc).replace(tzinfo=None)

        # ---------- 写 notebooklm_chats ----------
        chat_id = new_notebooklm_chat_id()
        chat_repo = self._chat_repo(context, rag_factory)
        if chat_repo is not None:
            try:
                chat_repo.create(
                    NotebookLMChat(
                        chat_id=chat_id,
                        thread_id=str(thread_id) if thread_id else None,
                        notebook_id=notebook_id,
                        session_id=context.session_id,
                        agent_run_id=None,  # SignalAgent 路径暂无 agent_run 概念
                        agent_step_id=None,
                        purpose=purpose,
                        query_text=query,
                        queried_source_ids=[],
                        answer_text=answer_text,
                        inline_citations=inline_citations,
                        pseudo_chunk_ids=pseudo_chunk_ids,
                        cache_hit=False,
                        error=None,
                        created_at=now,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                _LOG.warning("failed to record notebooklm_chat row: %s", exc)

        # ---------- 写 rag_claims (knowledge grounding 闭环) ----------
        rag_claim_id = new_rag_claim_id()
        rag_claim_repo = getattr(rag_factory, "rag_claim_repo", None)
        if rag_claim_repo is not None:
            try:
                source_chunk_ids = [
                    ic.source_id or f"NLM_CITE_INDEX::{ic.index}"
                    for ic in inline_citations
                ]
                source_document_ids = sorted({
                    ic.document_id for ic in inline_citations if ic.document_id
                })
                rag_claim_repo.create(
                    RAGClaim(
                        rag_claim_id=rag_claim_id,
                        session_id=context.session_id,
                        agent_run_id=None,
                        agent_step_id=None,
                        claim_type=purpose,
                        claim_text=answer_text,
                        source_document_ids=source_document_ids,
                        source_chunk_ids=source_chunk_ids,
                        source_card_ids=[],
                        related_evidence_ids=related_evidence_ids,
                        related_hypothesis_ids=related_hypothesis_ids,
                        related_skill_names=[self.action_card.name],
                        applicability=None,
                        confidence=None,
                        limitations=[],
                        created_at=now,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                _LOG.warning("failed to record rag_claim row: %s", exc)

        # ---------- 写 citations (per inline citation) ----------
        citation_ids: list[str] = []
        citation_repo = getattr(rag_factory, "citation_repo", None)
        if citation_repo is not None:
            for ic in inline_citations:
                try:
                    citation_id = new_citation_id()
                    source_doc_id = ic.document_id or (
                        f"NLM_SRC::{ic.source_id}" if ic.source_id
                        else f"NLM_INDEX::{ic.index}"
                    )
                    citation_repo.create(
                        CitationRecord(
                            citation_id=citation_id,
                            source_document_id=source_doc_id,
                            source_chunk_id=ic.source_id,
                            source_card_id=None,
                            title=None,
                            authors=[],
                            year=None,
                            venue=None,
                            url=None,
                            doi=None,
                            cited_text_preview=(ic.text_span or "")[:200] or None,
                            citation_context=f"NotebookLM inline [{ic.index}]",
                            rag_claim_id=rag_claim_id,
                            session_id=context.session_id,
                            created_at=now,
                        )
                    )
                    citation_ids.append(citation_id)
                except Exception as exc:  # noqa: BLE001
                    _LOG.warning("failed to record citation row: %s", exc)
                    continue

        # ---------- 构造 evidence (RAG grounding 类型, supports 留空) ----------
        observed = {
            "purpose": purpose,
            "query": query,
            "notebook_id": notebook_id,
            "chat_id": chat_id,
            "rag_claim_id": rag_claim_id,
            "thread_id": thread_id,
            "answer_text": answer_text,
            "answer_length": len(answer_text),
            "inline_citation_count": len(inline_citations),
            "citation_ids": citation_ids,
            "source_document_ids_resolved": sum(1 for ic in inline_citations if ic.document_id),
        }
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="rag_grounding",
            method=self.action_card.name,
            confidence_hint=0.5 if answer_text else 0.1,
            observed=observed,
            supports=[],   # RAG 是 grounding, 不直接驱动 hypothesis 评分
            refutes=[],
            does_not_prove=self.action_card.does_not_prove or ["fault_localization"],
            limitations=[
                "RAG answer is bounded by NotebookLM source coverage; absent literature ≠ refutation.",
            ],
            assumptions=[
                "NotebookLM notebook contains relevant domain literature for the query.",
            ],
            quality_flags=[] if answer_text else ["empty_rag_answer"],
            recommended_next_questions=[],
        )

        output: dict[str, Any] = {
            "status": "ok",
            "purpose": purpose,
            "query": query,
            "chat_id": chat_id,
            "rag_claim_id": rag_claim_id,
            "answer_text": answer_text,
            "answer_length": len(answer_text),
            "inline_citation_count": len(inline_citations),
            "citation_ids": citation_ids,
            "thread_id": thread_id,
            "notebook_id": notebook_id,
        }
        return SkillResult(output=output, evidences=[evidence])

    # ------------------------------------------------------------------
    # 工具方法
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_query(parameters: dict[str, object]) -> str:
        for key in ("query", "question"):
            v = parameters.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""

    def _resolve_purpose(self, parameters: dict[str, object]) -> str:
        override = parameters.get("purpose")
        if isinstance(override, str) and override in _VALID_PURPOSES:
            return override
        return self._default_purpose

    @staticmethod
    def _extract_id_list(parameters: dict[str, object], key: str) -> list[str]:
        raw = parameters.get(key) or []
        if not isinstance(raw, list):
            return []
        return [s for s in raw if isinstance(s, str) and s]

    @staticmethod
    def _parse_source_index_map(citations_field: object) -> dict[int, str]:
        """复用 PoC 解析 NotebookLM `citations` 字段的逻辑 (0.2.0 通常缺失)。"""
        out: dict[int, str] = {}
        if not isinstance(citations_field, list):
            return out
        for entry in citations_field:
            if not isinstance(entry, dict):
                continue
            idx = entry.get("index") or entry.get("number") or entry.get("citationIndex")
            sid = entry.get("source_id") or entry.get("sourceId") or entry.get("id")
            if idx is None or not sid:
                continue
            try:
                out[int(idx)] = str(sid)
            except (TypeError, ValueError):
                continue
        return out

    @staticmethod
    def _chat_repo(context: SkillExecutionContext, rag_factory: object):
        # rag_factory 暴露 chat_repo 时优先用; 否则尝试 context.repositories
        repo = getattr(rag_factory, "chat_repo", None)
        if repo is not None:
            return repo
        return context.repositories.get("notebooklm_chat_repository")

    def _local_fallback_result(
        self,
        context: SkillExecutionContext,
        rag_factory: object,
        *,
        purpose: str,
        query: str,
        related_evidence_ids: list[str],
        related_hypothesis_ids: list[str],
        notebooklm_error: str,
    ) -> SkillResult | None:
        """G2: 本地 hybrid 检索兜底 —— 返回 None 表示兜底也不可用 (调用方走 rag_unavailable)。

        rag_claims.limitations 标注 ``backend:local_fallback`` + 原始 NotebookLM 错误,
        evidence.observed.backend 同步标注, 报告引用时可见来源降级。
        """
        pipeline = getattr(rag_factory, "local_retrieval_pipeline", None)
        if pipeline is None:
            return None
        try:
            result = pipeline.run(
                purpose=purpose,
                query_text=query,
                session_context=None,
                top_k=5,
                session_id=context.session_id,
            )
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("G2 local fallback retrieval failed: %s", exc)
            return None
        items = [it for it in (getattr(result, "items", None) or []) if (getattr(it, "text", "") or "").strip()]
        if not items:
            return None
        top_items = items[:5]
        answer_text = "\n\n".join(
            f"[{i + 1}] {it.text.strip()[:600]}" for i, it in enumerate(top_items)
        )
        source_chunk_ids = [it.chunk_id for it in top_items if it.chunk_id]
        source_document_ids = sorted({it.document_id for it in top_items if it.document_id})
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        rag_claim_id = new_rag_claim_id()
        rag_claim_repo = getattr(rag_factory, "rag_claim_repo", None)
        if rag_claim_repo is not None:
            try:
                rag_claim_repo.create(
                    RAGClaim(
                        rag_claim_id=rag_claim_id,
                        session_id=context.session_id,
                        agent_run_id=None,
                        agent_step_id=None,
                        claim_type=purpose,
                        claim_text=answer_text,
                        source_document_ids=source_document_ids,
                        source_chunk_ids=source_chunk_ids,
                        source_card_ids=[],
                        related_evidence_ids=related_evidence_ids,
                        related_hypothesis_ids=related_hypothesis_ids,
                        related_skill_names=[self.action_card.name],
                        applicability=None,
                        confidence=None,
                        limitations=[
                            "backend:local_fallback",
                            f"notebooklm_error:{notebooklm_error[:150]}",
                        ],
                        created_at=now,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                _LOG.warning("failed to record fallback rag_claim row: %s", exc)

        observed = {
            "purpose": purpose,
            "query": query,
            "backend": "local_fallback",
            "notebooklm_error": notebooklm_error[:300],
            "rag_claim_id": rag_claim_id,
            "answer_text": answer_text,
            "answer_length": len(answer_text),
            "retrieved_chunk_ids": source_chunk_ids,
            "retrieved_document_ids": source_document_ids,
        }
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="rag_grounding",
            method=self.action_card.name,
            confidence_hint=0.35,
            observed=observed,
            supports=[],
            refutes=[],
            does_not_prove=self.action_card.does_not_prove or ["fault_localization"],
            limitations=[
                "NotebookLM unavailable; answer composed from local hybrid retrieval chunks (no LLM synthesis).",
            ],
            assumptions=["Local index covers the same literature corpus as the NotebookLM notebook."],
            quality_flags=["rag_local_fallback"],
            recommended_next_questions=[],
        )
        output: dict[str, Any] = {
            "status": "ok",
            "backend": "local_fallback",
            "purpose": purpose,
            "query": query,
            "rag_claim_id": rag_claim_id,
            "answer_text": answer_text,
            "answer_length": len(answer_text),
            "notebooklm_error": notebooklm_error[:300],
        }
        return SkillResult(output=output, evidences=[evidence])

    def _empty_result(
        self,
        context: SkillExecutionContext,
        *,
        status: str,
        error: str,
        quality_flag: str,
        purpose: str | None = None,
        query: str | None = None,
    ) -> SkillResult:
        """RAG 调不通时仍返回一条 evidence (BaseSkill 契约: 至少 1 条)."""
        observed = {
            "status": status,
            "error": error,
            "purpose": purpose or self._default_purpose,
            "query": query or "",
        }
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="rag_grounding",
            method=self.action_card.name,
            confidence_hint=0.0,
            observed=observed,
            supports=[],
            refutes=[],
            does_not_prove=self.action_card.does_not_prove or ["fault_localization"],
            limitations=[
                "RAG call did not produce knowledge grounding; downstream report cannot cite literature.",
            ],
            assumptions=[],
            quality_flags=[quality_flag],
            recommended_next_questions=[],
        )
        return SkillResult(output={"status": status, "error": error}, evidences=[evidence])
