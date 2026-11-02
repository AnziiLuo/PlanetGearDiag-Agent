"""阶段六 b: ``NotebookLMRAGBackend`` —— 把 NotebookLM 的 chat-with-sources
能力适配成 ``RAGBackend`` 接口。

数据流(规划文档第 5 节):

ingest_file / ingest_text
    ↓ DocumentIngestService 构造 DocumentRecord (复用本地 normalizer)
    ↓ document_repo.create / hash dedup
    ↓ NotebookManager.ensure_notebook
    ↓ client.add_file_source / add_url_source / add_text_source
    ↓ source_mapper.bind (notebooklm_sources 表)
    ↓ 不创建 chunk / embedding / 知识卡

run (检索)
    ↓ NotebookManager.ensure_notebook
    ↓ source_mapper.filter_sources_by_metadata (asset_type / methods 过滤)
    ↓ AnswerCache.get
    ↓ 缓存未命中: client.send_chat
    ↓ AnswerParser.parse → pseudo-chunks + inline_citations
    ↓ chat_repo.create + AnswerCache.set
    ↓ retrieval_query / retrieval_result 落库 (与本地 backend 一致)
    ↓ 返回 RetrievalResult(items=pseudo_chunks, warnings=[granularity=source, ...])

注意事项
--------
- ``consent`` 检查在 ``build`` 阶段做,确保用户没主动同意时不会启动 backend;
- 默认 metadata 注水: pseudo-chunks 的 metadata 复制自 documents 表的字段
  (asset_types / methods / operating_conditions / evidence_level),
  ApplicabilityChecker / RuleBasedReranker 不需要改动也能识别;
- ``warnings`` 永远包含 ``granularity=source`` (规划要求),让阶段 7 报告渲染器
  在 NotebookLM 模式下使用更保守措辞。
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.ids import (
    new_notebooklm_chat_id,
    new_retrieval_query_id,
)
from db.repositories.document_repository import DocumentRepository
from db.repositories.notebooklm_chat_repository import NotebookLMChatRepository
from db.repositories.notebooklm_notebook_repository import NotebookLMNotebookRepository
from db.repositories.notebooklm_source_repository import NotebookLMSourceRepository
from db.repositories.retrieval_query_repository import RetrievalQueryRepository
from db.repositories.retrieval_result_repository import RetrievalResultRepository
from rag.backends.base import RAGBackend
from rag.backends.notebooklm.answer_cache import AnswerCache
from rag.backends.notebooklm.answer_parser import AnswerParser
from rag.backends.notebooklm.client import NotebookLMClient
from rag.backends.notebooklm.errors import (
    NotebookLMError,
    NotebookLMNotEnabled,
)
from rag.backends.notebooklm.notebook_manager import NotebookManager
from rag.backends.notebooklm.session_manager import SessionManager
from rag.backends.notebooklm.source_mapper import SourceMapper
from rag.document_ingestion.ingest_documents import DocumentIngestService
from rag.pipelines.ingest_pipeline import IngestResult
from schemas.document_schema import DocumentRecord
from schemas.notebooklm_schema import (
    NotebookLMChat,
    NotebookLMSource,
)
from schemas.retrieval_schema import RetrievalQuery, RetrievalResult, RetrievedItem


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ensure_consent(notebooklm_config: dict[str, Any]) -> None:
    """规划要求:必须 consent=true 才能启用 NotebookLM 后端。"""
    nlm = (notebooklm_config or {}).get("notebooklm") or notebooklm_config or {}
    if not nlm.get("consent"):
        raise NotebookLMNotEnabled(
            "NotebookLM backend requires explicit consent. "
            "Set notebooklm.consent=true in configs/notebooklm.yaml after confirming "
            "that uploading source documents to Google NotebookLM is acceptable."
        )
    if not nlm.get("enabled"):
        raise NotebookLMNotEnabled(
            "NotebookLM backend is configured but notebooklm.enabled=false. "
            "Set enabled=true in configs/notebooklm.yaml to activate it."
        )


class NotebookLMRAGBackend(RAGBackend):
    """通过 NotebookLM 提供 chat-with-sources RAG 的后端。"""

    backend_name = "notebooklm"

    def __init__(
        self,
        *,
        client: NotebookLMClient,
        notebook_manager: NotebookManager,
        source_mapper: SourceMapper,
        answer_parser: AnswerParser,
        answer_cache: AnswerCache,
        session_manager: SessionManager,
        document_repo: DocumentRepository,
        notebook_repo: NotebookLMNotebookRepository,
        source_repo: NotebookLMSourceRepository,
        chat_repo: NotebookLMChatRepository,
        query_repo: RetrievalQueryRepository | None = None,
        result_repo: RetrievalResultRepository | None = None,
        ingest_service: DocumentIngestService | None = None,
        granularity_warning: bool = True,
    ) -> None:
        self.client = client
        self.notebook_manager = notebook_manager
        self.source_mapper = source_mapper
        self.answer_parser = answer_parser
        self.answer_cache = answer_cache
        self.session_manager = session_manager
        self.document_repo = document_repo
        self.notebook_repo = notebook_repo
        self.source_repo = source_repo
        self.chat_repo = chat_repo
        self.query_repo = query_repo
        self.result_repo = result_repo
        self.ingest_service = ingest_service or DocumentIngestService()
        self.granularity_warning = granularity_warning

    # ------------------------------------------------------------------
    # ingest
    # ------------------------------------------------------------------
    def ingest_file(
        self,
        *,
        file_path: Path,
        raw_metadata: dict | None = None,
        document_type: str | None = None,
    ) -> IngestResult:
        record, _loaded = self.ingest_service.ingest_path(file_path, raw_metadata)
        if document_type:
            record = record.model_copy(update={"document_type": document_type})
        return self._ingest_common(record=record, file_path=file_path, url=None, text=None)

    def ingest_text(
        self,
        *,
        filename: str,
        text: str,
        raw_metadata: dict | None = None,
        document_type: str | None = None,
    ) -> IngestResult:
        record, _loaded = self.ingest_service.ingest_text(
            filename=filename,
            text=text,
            raw_metadata=raw_metadata,
            document_type=document_type or "unknown",
        )
        return self._ingest_common(record=record, file_path=None, url=None, text=text, title=filename)

    def _ingest_common(
        self,
        *,
        record: DocumentRecord,
        file_path: Path | None,
        url: str | None,
        text: str | None,
        title: str | None = None,
    ) -> IngestResult:
        warnings: list[str] = []
        # 1) hash dedup (与 LocalBackend 一致)
        existing = self.document_repo.get_by_hash(record.file_hash)
        if existing is not None:
            record = existing
        else:
            record = self.document_repo.create(record)

        # 2) 选/建 notebook (per_session 模式当前不在本接口,留作 Step 6 UI 决定)
        notebook = self.notebook_manager.ensure_notebook(session_id=None)

        # 3) 已经有同 document_id 对应的 source → 复用,避免重复上传
        existing_source = self.source_repo.get_by_document(record.document_id)
        if existing_source is not None:
            return IngestResult(
                document=record,
                chunks=[],
                cards=[],
                embeddings=[],
                warnings=warnings,
                backend_name=self.backend_name,
                extra={
                    "notebook_id": notebook.notebook_id,
                    "source_id": existing_source.source_id,
                    "deduplicated": True,
                },
            )

        # 4) 调 client 上传
        try:
            if file_path is not None:
                payload = self.client.add_file_source(notebook.notebook_id, file_path)
                source_kind = "file"
                original_uri = str(file_path)
            elif url is not None:
                payload = self.client.add_url_source(notebook.notebook_id, url)
                source_kind = "url"
                original_uri = url
            elif text is not None:
                payload = self.client.add_text_source(
                    notebook.notebook_id,
                    title or record.filename,
                    text,
                )
                source_kind = "text"
                original_uri = f"text://{title or record.filename}"
            else:
                raise ValueError("ingest needs file_path / url / text")
        except NotebookLMError as exc:
            warnings.append(f"upload_failed: {exc.__class__.__name__}: {exc}")
            return IngestResult(
                document=record,
                chunks=[],
                cards=[],
                embeddings=[],
                warnings=warnings,
                backend_name=self.backend_name,
                extra={"notebook_id": notebook.notebook_id, "error": str(exc)},
            )

        source_id = str(payload.get("source_id") or payload.get("id") or "")
        if not source_id:
            warnings.append("upload_response_missing_source_id")
            return IngestResult(
                document=record,
                chunks=[],
                cards=[],
                embeddings=[],
                warnings=warnings,
                backend_name=self.backend_name,
                extra={"notebook_id": notebook.notebook_id, "raw": payload},
            )

        # 5) 写本地 source 表 + 同步 source_count
        bound = self.source_mapper.bind(
            NotebookLMSource(
                source_id=source_id,
                notebook_id=notebook.notebook_id,
                document_id=record.document_id,
                source_kind=source_kind,  # type: ignore[arg-type]
                original_uri=original_uri,
                title=record.metadata.title or record.filename,
                summary=None,
                upload_status="uploaded",
                created_at=_utcnow_naive(),
            )
        )
        self.notebook_repo.increment_source_count(notebook.notebook_id, delta=1)

        # 6) 异步抓 summary(client 占位实现,Step 4 已留扩展位)
        summary = ""
        try:
            summary = self.client.get_source_summary(source_id)
        except NotebookLMError:
            summary = ""
        if summary:
            self.source_repo.update_summary(source_id, summary)

        # 7) 同步 documents 表的 status 字段
        self.document_repo.update_status(
            record.document_id,
            chunk_status="not_applicable",
            embedding_status="not_applicable",
        )

        return IngestResult(
            document=record,
            chunks=[],
            cards=[],
            embeddings=[],
            warnings=warnings,
            backend_name=self.backend_name,
            extra={
                "notebook_id": notebook.notebook_id,
                "source_id": bound.source_id,
            },
        )

    # ------------------------------------------------------------------
    # retrieve
    # ------------------------------------------------------------------
    def run(
        self,
        *,
        purpose: str,
        query_text: str,
        session_context: dict | None = None,
        top_k: int = 8,
        session_id: str | None = None,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> RetrievalResult:
        warnings: list[str] = []
        if self.granularity_warning:
            warnings.append("granularity=source")

        # 1) ensure notebook
        notebook = self.notebook_manager.ensure_notebook(session_id=session_id)

        # 2) source 过滤
        candidate_sources = self.source_mapper.filter_sources_by_metadata(
            notebook.notebook_id,
            session_context=session_context,
            max_sources=max(top_k * 2, 16),
        )
        source_ids = [s.source_id for s in candidate_sources]
        document_id_by_source = {s.source_id: s.document_id for s in candidate_sources}

        # 3) 持久化 RetrievalQuery (与 LocalBackend 一致,确保 trace 可重放)
        query = RetrievalQuery(
            query_id=new_retrieval_query_id(),
            session_id=session_id,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
            purpose=purpose,  # type: ignore[arg-type]
            query_text=query_text,
            expanded_queries=[],
            metadata_filters={"backend": "notebooklm", "source_count": len(source_ids)},
            top_k=top_k,
            created_at=_utcnow_naive(),
        )
        if self.query_repo is not None:
            self.query_repo.create(query)

        # 当 NotebookManager 显式指定 ``shared_notebook_id`` 时,sources 由用户在
        # NotebookLM 网页端管理,本地 ``notebooklm_sources`` 表会一直为空 →
        # ``source_ids`` 永远是 [];此时我们不能因为"过滤后空"就早返回,而应让
        # CLI 默认使用 notebook 内全部 source(``--source-ids`` flag 省略时即此语义)。
        external_sources_mode = bool(getattr(self.notebook_manager, "shared_notebook_id", None))
        if not source_ids and not external_sources_mode:
            warnings.append("no_sources_after_filter")
            return self._build_empty_result(query, warnings)
        if not source_ids:
            warnings.append("external_sources_use_all")

        # 4) cache 命中?
        cache_key = self.answer_cache.make_key(
            query_text=query_text,
            source_ids=source_ids,
            extra=purpose,
        )
        cached = self.answer_cache.get(cache_key)
        if cached is not None:
            warnings.append("cache_hit")
            self._record_chat(
                query=query,
                notebook_id=notebook.notebook_id,
                source_ids=source_ids,
                cached_payload=cached,
                cache_hit=True,
            )
            return RetrievalResult(
                query_id=query.query_id,
                purpose=query.purpose,
                items=cached["pseudo_chunks"],
                retrieval_mode="hybrid",
                warnings=warnings,
                created_at=_utcnow_naive(),
            )

        # 5) 真正调 NotebookLM
        try:
            chat_resp = self.client.send_chat(notebook.notebook_id, query_text, source_ids)
        except NotebookLMError as exc:
            warnings.append(f"chat_failed: {exc.__class__.__name__}: {exc}")
            self._record_chat(
                query=query,
                notebook_id=notebook.notebook_id,
                source_ids=source_ids,
                cached_payload=None,
                cache_hit=False,
                answer_text="",
                error=str(exc),
            )
            return self._build_empty_result(query, warnings)

        answer_text = str(chat_resp.get("text") or chat_resp.get("answer") or "")
        thread_id = chat_resp.get("threadId") or chat_resp.get("thread_id")

        # 6) parse → pseudo-chunks
        source_id_by_index = self._build_index_map(chat_resp, source_ids)
        parsed = self.answer_parser.parse(
            answer_text=answer_text,
            source_id_by_index=source_id_by_index,
            notebook_id=notebook.notebook_id,
            document_id_by_source=document_id_by_source,
        )

        # 7) metadata 注水: 让 ApplicabilityChecker / RuleBasedReranker 仍能工作
        for chunk in parsed.pseudo_chunks:
            self._inject_metadata(chunk, candidate_sources)

        # 8) 写 chat 审计
        self._record_chat(
            query=query,
            notebook_id=notebook.notebook_id,
            source_ids=source_ids,
            cached_payload=None,
            cache_hit=False,
            answer_text=answer_text,
            thread_id=thread_id,
            inline_citations=parsed.inline_citations,
            pseudo_chunk_ids=[c.chunk_id for c in parsed.pseudo_chunks if c.chunk_id],
        )

        # 9) 写缓存
        self.answer_cache.set(
            cache_key,
            {
                "answer_text": answer_text,
                "thread_id": thread_id,
                "pseudo_chunks": parsed.pseudo_chunks,
                "inline_citations": [c.model_dump() for c in parsed.inline_citations],
            },
        )

        # 10) 写 RetrievalResult 落库
        result = RetrievalResult(
            query_id=query.query_id,
            purpose=query.purpose,
            items=parsed.pseudo_chunks[:top_k],
            retrieval_mode="hybrid",
            warnings=warnings,
            created_at=_utcnow_naive(),
        )
        if self.result_repo is not None:
            self.result_repo.create(result)
        return result

    # ------------------------------------------------------------------
    # 维护
    # ------------------------------------------------------------------
    def delete_document(self, document_id: str) -> bool:
        # 1) 删远端 source(失败也继续,本地仍要清干净)
        binding = self.source_mapper.get_source_for_document(document_id)
        if binding is not None:
            self.client.delete_source(binding.source_id)
            self.source_mapper.unbind(binding.source_id)
            self.notebook_repo.increment_source_count(binding.notebook_id, delta=-1)
        # 2) 删本地 documents 表
        return self.document_repo.delete(document_id)

    def health(self) -> dict:
        status = self.session_manager.status()
        return {
            "ok": status.ok,
            "backend": self.backend_name,
            "details": {
                "session_status": status.reason or "ok",
                "transport": status.transport,
                "cache_size": len(self.answer_cache),
                "notebook_count": len(self.notebook_repo.list_all()),
            },
            "warnings": [] if status.ok else [f"session_unhealthy: {status.reason}"],
        }

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------
    @staticmethod
    def _build_index_map(chat_resp: dict[str, Any], source_ids: list[str]) -> dict[int, str]:
        """根据 NotebookLM 返回的 citations 字段建立 ``[1]→source_id`` 映射;
        缺失时退化为按 source_ids 的提交顺序赋编号(兜底)。"""
        citations = chat_resp.get("citations") or []
        if isinstance(citations, list) and citations:
            mapping: dict[int, str] = {}
            for entry in citations:
                if not isinstance(entry, dict):
                    continue
                idx = entry.get("index") or entry.get("number") or entry.get("citationIndex")
                sid = entry.get("source_id") or entry.get("sourceId") or entry.get("id")
                if idx is None or not sid:
                    continue
                try:
                    mapping[int(idx)] = str(sid)
                except (TypeError, ValueError):
                    continue
            if mapping:
                return mapping
        # 兜底: 1-based 编号
        return {idx + 1: sid for idx, sid in enumerate(source_ids)}

    def _inject_metadata(
        self,
        chunk: RetrievedItem,
        candidate_sources,
    ) -> None:
        """从对应 document 把元数据复制到 pseudo-chunk.metadata,
        让下游 ApplicabilityChecker / RuleBasedReranker 还能用。"""
        primary = chunk.metadata.get("primary_source_id")
        if not primary:
            return
        match = next((s for s in candidate_sources if s.source_id == primary), None)
        if match is None:
            return
        document = self.document_repo.get(match.document_id)
        if document is None:
            return
        chunk.metadata.update(
            {
                "asset_types": list(document.metadata.asset_types or []),
                "operating_conditions": list(document.metadata.operating_conditions or []),
                "methods": list(document.metadata.methods or []),
                "signal_types": list(document.metadata.signal_types or []),
                "fault_types": list(document.metadata.fault_types or []),
                "evidence_level": document.metadata.evidence_level,
                "title": document.metadata.title,
                "year": document.metadata.year,
                "document_type": document.document_type,
            }
        )
        chunk.document_id = document.document_id

    def _record_chat(
        self,
        *,
        query: RetrievalQuery,
        notebook_id: str,
        source_ids: list[str],
        cached_payload: dict | None,
        cache_hit: bool,
        answer_text: str = "",
        thread_id: str | None = None,
        inline_citations: list | None = None,
        pseudo_chunk_ids: list[str] | None = None,
        error: str | None = None,
    ) -> None:
        if cached_payload is not None and cache_hit:
            answer_text = cached_payload.get("answer_text", "")
            thread_id = cached_payload.get("thread_id")
            inline_citations = [
                # cached 的 inline_citations 是 dict 列表,直接 model_validate
                _safe_inline(c) for c in (cached_payload.get("inline_citations") or [])
            ]
            pseudo_chunk_ids = [c.chunk_id for c in cached_payload.get("pseudo_chunks", []) if c.chunk_id]

        self.chat_repo.create(
            NotebookLMChat(
                chat_id=new_notebooklm_chat_id(),
                thread_id=thread_id,
                notebook_id=notebook_id,
                session_id=query.session_id,
                agent_run_id=query.agent_run_id,
                agent_step_id=query.agent_step_id,
                purpose=str(query.purpose),
                query_text=query.query_text,
                queried_source_ids=list(source_ids),
                answer_text=answer_text,
                inline_citations=inline_citations or [],
                pseudo_chunk_ids=pseudo_chunk_ids or [],
                cache_hit=cache_hit,
                error=error,
                created_at=_utcnow_naive(),
            )
        )

    def _build_empty_result(self, query: RetrievalQuery, warnings: list[str]) -> RetrievalResult:
        result = RetrievalResult(
            query_id=query.query_id,
            purpose=query.purpose,
            items=[],
            retrieval_mode="hybrid",
            warnings=warnings,
            created_at=_utcnow_naive(),
        )
        if self.result_repo is not None:
            self.result_repo.create(result)
        return result


def _safe_inline(payload):
    from schemas.notebooklm_schema import InlineCitation
    if isinstance(payload, InlineCitation):
        return payload
    return InlineCitation.model_validate(payload)
