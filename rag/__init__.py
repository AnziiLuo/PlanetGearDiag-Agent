"""阶段六:知识增强 RAG 层 (Knowledge-enhanced RAG Layer)。

子模块组织(对应 ``阶段六规划.md`` 5 节):
- ``rag.document_ingestion``  : 各种格式的 Loader,把文件变成纯文本 + 页码
- ``rag.parsing``             : 在纯文本上做结构化抽取(章节/公式/表格/图注/参考文献)
- ``rag.chunking``            : 把抽取结果切成可检索的 chunk
- ``rag.knowledge_cards``     : 由 chunk 构造 PaperCard / MethodCard 等
- ``rag.embedding``           : Embedding provider 与缓存
- ``rag.retrieval``           : 向量 / BM25 / 混合检索 + reranker
- ``rag.grounding``           : RAGClaim 构造、citation manager、claim verifier
- ``rag.pipelines``           : ingest / card_build / retrieval / answer / grounding 流水线
- ``rag.factory``             : 给 Orchestrator / API / 测试统一装配的 DI 容器

设计原则(规划 22 节):
1. RAG 不替代证据,只为 evidence 提供 grounding;
2. 检索结果必须经适用性检查 (asset/operating_condition/method 不一致就降分);
3. ToolSelector 优先读 KnowledgeCard,而不是裸 chunk;
4. 所有 RAG claim 必须保留 source_chunk_id 或 source_card_id;
5. 检索结果不足应返回 ``insufficient_retrieval_context``,严禁 LLM 幻觉。
"""
