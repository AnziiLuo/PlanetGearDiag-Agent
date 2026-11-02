from __future__ import annotations

from functools import lru_cache
from typing import Any

from sqlalchemy.orm import Session

from core.config import load_rag_config
from db.repositories.chunk_repository import ChunkRepository
from db.repositories.citation_repository import CitationRepository
from db.repositories.claim_verification_repository import ClaimVerificationRepository
from db.repositories.document_repository import DocumentRepository
from db.repositories.embedding_repository import EmbeddingRepository
from db.repositories.evidence_graph_repository import EvidenceGraphRepository
from db.repositories.knowledge_card_repository import KnowledgeCardRepository
from db.repositories.rag_claim_repository import RAGClaimRepository
from db.repositories.retrieval_query_repository import RetrievalQueryRepository
from db.repositories.retrieval_result_repository import RetrievalResultRepository
from rag.backends.base import RAGBackend
from rag.backends.factory import build_backend
from rag.embedding.embedding_pipeline import EmbeddingPipeline
from rag.embedding.mock_embedding_provider import MockEmbeddingProvider
from rag.grounding.applicability_checker import ApplicabilityChecker
from rag.grounding.citation_manager import CitationManager
from rag.grounding.claim_builder import ClaimBuilder
from rag.grounding.claim_verifier import ClaimVerifier
from rag.grounding.evidence_claim_linker import EvidenceClaimLinker
from rag.grounding.hypothesis_claim_linker import HypothesisClaimLinker
from rag.knowledge_cards.card_builder import KnowledgeCardBuilder
from rag.pipelines.card_build_pipeline import CardBuildPipeline
from rag.pipelines.grounding_pipeline import GroundingPipeline
from rag.pipelines.ingest_pipeline import IngestPipeline
from rag.pipelines.rag_answer_pipeline import RAGAnswerPipeline
from rag.retrieval.bm25_retriever import BM25Retriever
from rag.retrieval.metadata_filter_builder import MetadataFilterBuilder
from rag.retrieval.query_builder import RAGQueryBuilder
from rag.retrieval.query_expander import QueryExpander
from rag.retrieval.reranker import RuleBasedReranker
from rag.retrieval.retrieval_pipeline import RetrievalPipeline
from rag.retrieval.vector_retriever import VectorRetriever


@lru_cache(maxsize=1)
def _embedding_provider() -> MockEmbeddingProvider:
    """全局共享 MockEmbeddingProvider。

    Embedding 是无状态计算,跨 session 复用同一实例可避免重复初始化向量模型。
    阶段六默认走 Mock 实现以便 CI 不依赖外部 API;真实部署请在 ``rag.factory``
    中替换为 ``OpenAIEmbeddingProvider`` 或 ``LocalEmbeddingProvider``。
    """
    return MockEmbeddingProvider()


def get_rag_factory(db: Session) -> "RAGFactory":
    """FastAPI Depends 入口:每个请求新建一个 RAGFactory。"""
    return RAGFactory(db)


class RAGFactory:
    """RAG 组件统一装配 (Dependency Injection container)。

    立场:
    - 每个请求 / step 创建一个新工厂实例,绑定到当前 SQLAlchemy Session,
      避免跨请求脏数据;
    - Embedding provider 是无状态的,使用 ``lru_cache`` 全局共享;
    - 把 chunk_repo / card_repo / embedding_repo 等仓储集中管理,
      避免 Agent / API / Skill 各自实例化导致 session 泄漏。

    引入 RAGBackend 抽象:
    - 工厂在初始化期完成本地依赖装配,然后调 ``rag.backends.factory.build_backend``
      生成 ``self.backend``;
    - ``answer_pipeline`` 不再直接绑定 ``RetrievalPipeline``,改成绑定 ``self.backend``,
      因为后者实现了与 ``RetrievalPipeline.run`` 一致的接口(鸭子兼容);
    - ``self.retrieval_pipeline`` 仍然作为公共属性保留,本地后端时指向真正的
      ``RetrievalPipeline`` 实例,NotebookLM 后端时指向 backend 自身(逻辑等价);
    - 这样 ``RAGAgent`` / ``Orchestrator.run_rag_for_*`` / 现有 e2e 测试都不需要改动。

    主要属性(只读):
    - ``backend``            : 当前生效的 ``RAGBackend``
    - ``ingest_pipeline``    : 文件 → document/chunks/cards/embeddings(本地)
    - ``card_build_pipeline``: 已有 chunks → 重建 KnowledgeCard
    - ``retrieval_pipeline`` : 鸭子类型 retrieval(本地走 RetrievalPipeline,远端走 backend)
    - ``answer_pipeline``    : query → RAGClaim 列表 + 落库
    - ``grounding_pipeline`` : RAGClaim → CitationRecord + ClaimVerificationResult
    - ``evidence_linker``/``hypothesis_linker`` : 把 RAGClaim 串到 EvidenceGraph

    阶段六的 Orchestrator/Routes 都只持有本工厂的 facade,不触碰内部组件。
    """

    def __init__(
        self,
        db: Session,
        *,
        rag_config: dict[str, Any] | None = None,
        notebooklm_factory=None,
    ) -> None:
        """构造 RAGFactory。

        参数:
        - ``rag_config``         : 优先使用调用方传入的 dict(便于测试);
          为 ``None`` 时调 ``load_rag_config()`` 从 ``configs/rag.yaml`` 加载。
        - ``notebooklm_factory`` : 可选,Step 5 通过此回调把 NotebookLMRAGBackend
          的构造能力注入,本步骤无需提供。
        """
        self.db = db
        # 1) 装配仓储
        self._embedding_repo = EmbeddingRepository(db)
        self._chunk_repo = ChunkRepository(db)
        self._document_repo = DocumentRepository(db)
        self._card_repo = KnowledgeCardRepository(db)
        self._query_repo = RetrievalQueryRepository(db)
        self._result_repo = RetrievalResultRepository(db)
        self._rag_claim_repo = RAGClaimRepository(db)
        self._citation_repo = CitationRepository(db)
        self._verification_repo = ClaimVerificationRepository(db)
        self._evidence_graph_repo = EvidenceGraphRepository(db)
        # 2) 装配本地嵌入与 retriever(本地后端必需,NotebookLM 后端用不到但保留也无副作用)
        self._provider = _embedding_provider()
        self._embedding_pipeline = EmbeddingPipeline(
            provider=self._provider,
            embedding_repo=self._embedding_repo,
            chunk_repo=self._chunk_repo,
        )
        self._vector_retriever = VectorRetriever(
            embedding_pipeline=self._embedding_pipeline,
            embedding_repo=self._embedding_repo,
            chunk_repo=self._chunk_repo,
            card_repo=self._card_repo,
        )
        self._bm25_retriever = BM25Retriever(self._chunk_repo)
        self._local_retrieval_pipeline = RetrievalPipeline(
            vector_retriever=self._vector_retriever,
            bm25_retriever=self._bm25_retriever,
            reranker=RuleBasedReranker(),
            filter_builder=MetadataFilterBuilder(),
            query_builder=RAGQueryBuilder(),
            query_expander=QueryExpander(),
            query_repo=self._query_repo,
            result_repo=self._result_repo,
        )
        self._card_builder = KnowledgeCardBuilder()
        self._local_ingest_pipeline = IngestPipeline(
            document_repo=self._document_repo,
            chunk_repo=self._chunk_repo,
            card_repo=self._card_repo,
            embedding_repo=self._embedding_repo,
            embedding_pipeline=self._embedding_pipeline,
            card_builder=self._card_builder,
        )
        self._card_build_pipeline = CardBuildPipeline(
            document_repo=self._document_repo,
            chunk_repo=self._chunk_repo,
            card_repo=self._card_repo,
            card_builder=self._card_builder,
        )
        # 3) 装配 backend (阶段六 b 新增)
        self._rag_config = rag_config if rag_config is not None else load_rag_config()
        self._backend: RAGBackend = build_backend(
            db=db,
            rag_config=self._rag_config,
            ingest_pipeline=self._local_ingest_pipeline,
            retrieval_pipeline=self._local_retrieval_pipeline,
            document_repo=self._document_repo,
            notebooklm_factory=notebooklm_factory,
        )
        # 4) answer_pipeline 现在通过 backend.run 检索,本地/NotebookLM 行为一致
        self._claim_builder = ClaimBuilder(applicability_checker=ApplicabilityChecker())
        self._answer_pipeline = RAGAnswerPipeline(
            retrieval_pipeline=self._backend,  # 鸭子类型: backend.run() 与 RetrievalPipeline.run() 等价
            claim_builder=self._claim_builder,
            rag_claim_repo=self._rag_claim_repo,
        )
        self._citation_manager = CitationManager(
            document_repo=self._document_repo,
            chunk_repo=self._chunk_repo,
        )
        self._grounding_pipeline = GroundingPipeline(
            citation_manager=self._citation_manager,
            claim_verifier=ClaimVerifier(),
            citation_repo=self._citation_repo,
            verification_repo=self._verification_repo,
            chunk_repo=self._chunk_repo,
        )
        self._evidence_linker = EvidenceClaimLinker(graph_repo=self._evidence_graph_repo)
        self._hypothesis_linker = HypothesisClaimLinker(graph_repo=self._evidence_graph_repo)

    # ------------------------------------------------------------------
    # 公共只读属性
    # ------------------------------------------------------------------
    @property
    def backend(self) -> RAGBackend:
        """当前生效的 RAGBackend(local 或 notebooklm)。"""
        return self._backend

    @property
    def backend_name(self) -> str:
        return self._backend.backend_name

    @property
    def document_repo(self) -> DocumentRepository:
        return self._document_repo

    @property
    def chunk_repo(self) -> ChunkRepository:
        return self._chunk_repo

    @property
    def card_repo(self) -> KnowledgeCardRepository:
        return self._card_repo

    @property
    def rag_claim_repo(self) -> RAGClaimRepository:
        return self._rag_claim_repo

    @property
    def citation_repo(self) -> CitationRepository:
        return self._citation_repo

    @property
    def verification_repo(self) -> ClaimVerificationRepository:
        return self._verification_repo

    @property
    def query_repo(self) -> RetrievalQueryRepository:
        return self._query_repo

    @property
    def ingest_pipeline(self):
        """Ingest 入口:本地后端返回 IngestPipeline,远端后端通过 backend 转发。

        阶段六 a 旧调用方(``factory.ingest_pipeline.run`` /
        ``factory.ingest_pipeline.run_text``)可继续工作 —— 因为
        ``LocalRAGBackend.ingest_file`` / ``ingest_text`` 内部仍走同一个对象。
        但是为了让"backend.type=notebooklm"时旧代码也能跑,我们在这里直接返回 backend,
        让 ``factory.ingest_pipeline.run(file)`` 等价 ``backend.ingest_file(file_path=file)``。
        """
        return _IngestPipelineFacade(self._backend, self._local_ingest_pipeline)

    @property
    def card_build_pipeline(self) -> CardBuildPipeline:
        return self._card_build_pipeline

    @property
    def retrieval_pipeline(self):
        """Retrieval 入口:鸭子类型,既可能是 RetrievalPipeline,也可能是 backend。

        阶段六 a 调用方主要使用 ``factory.retrieval_pipeline.run(...)``,而
        backend.run 与 RetrievalPipeline.run 签名一致,所以直接返回 backend。
        """
        return self._backend

    @property
    def local_retrieval_pipeline(self) -> RetrievalPipeline:
        """G2 (PoC改进建议): 本地 hybrid 检索管道 —— 无论 backend.type 是什么都已装配。

        NotebookLM 浏览器链路脆弱 (session.json + headless Chrome), 连续失败时
        query_rag 用它做透明降级; rag_claims.limitations 标注 backend 来源。
        """
        return self._local_retrieval_pipeline

    @property
    def answer_pipeline(self) -> RAGAnswerPipeline:
        return self._answer_pipeline

    @property
    def grounding_pipeline(self) -> GroundingPipeline:
        return self._grounding_pipeline

    @property
    def claim_builder(self) -> ClaimBuilder:
        return self._claim_builder

    @property
    def evidence_linker(self) -> EvidenceClaimLinker:
        return self._evidence_linker

    @property
    def hypothesis_linker(self) -> HypothesisClaimLinker:
        return self._hypothesis_linker

    @property
    def embedding_pipeline(self) -> EmbeddingPipeline:
        return self._embedding_pipeline


class _IngestPipelineFacade:
    """让 ``factory.ingest_pipeline.run(file)`` / ``run_text(...)`` 在两种 backend 下行为一致。

    本地后端: 直接代理到原 ``IngestPipeline`` 实例(完全等价于阶段六 a);
    NotebookLM 后端: 把调用桥接到 ``backend.ingest_file`` / ``backend.ingest_text``。

    旧调用方常常这样用::

        factory.ingest_pipeline.run(path, raw_metadata={...})
        factory.ingest_pipeline.run_text(filename=..., text=..., raw_metadata=..., document_type=...)

    本 facade 保证以上两种用法在 backend 切换后行为不变。
    """

    def __init__(self, backend: RAGBackend, local_pipeline: IngestPipeline) -> None:
        self._backend = backend
        self._local_pipeline = local_pipeline

    def __getattr__(self, item):
        # 任何 facade 没显式覆盖的属性都委托到本地 pipeline,保证测试中
        # 直接读 ``ingest_pipeline.section_chunker`` 等属性的代码继续工作。
        return getattr(self._local_pipeline, item)

    def run(self, path, raw_metadata: dict | None = None):
        if self._backend.backend_name == "local":
            return self._local_pipeline.run(path, raw_metadata=raw_metadata)
        return self._backend.ingest_file(file_path=path, raw_metadata=raw_metadata)

    def run_text(
        self,
        *,
        filename: str,
        text: str,
        raw_metadata: dict | None = None,
        document_type: str = "unknown",
    ):
        if self._backend.backend_name == "local":
            return self._local_pipeline.run_text(
                filename=filename,
                text=text,
                raw_metadata=raw_metadata,
                document_type=document_type,
            )
        return self._backend.ingest_text(
            filename=filename,
            text=text,
            raw_metadata=raw_metadata,
            document_type=document_type,
        )
