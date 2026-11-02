"""阶段六 b: RAG 后端抽象与具体实现。

为什么要这层抽象?
-----------------
阶段六(a)只有"本地 hybrid 检索 + 知识卡 + grounding"一种 RAG 路径,
但生产环境常常希望直接借助 Google NotebookLM 提供的检索能力,
让 LLM 通过 NotebookLM 的"chat with sources"协议拿答案。

为了不让 ``RAGAgent`` / ``RAGAnswerPipeline`` / ``Orchestrator`` 感知这种差异,
我们把 *ingest* 与 *retrieve* 抽象成统一接口 ``RAGBackend``,
``rag.factory.RAGFactory`` 根据 ``configs/rag.yaml::backend.type`` 选择具体实现:

- ``local``      → :class:`LocalRAGBackend` (阶段六 a 的现有逻辑)
- ``notebooklm`` → :class:`NotebookLMRAGBackend` (阶段六 b 新增)

对调用方来说:
- ``answer_pipeline`` / ``grounding_pipeline`` / ``RAGAgent`` 行为完全一致;
- backend 只暴露五个粗粒度方法: ``ingest_file`` / ``ingest_text`` / ``run`` /
  ``delete_document`` / ``health``;
- 其中 ``run()`` 故意与 ``RetrievalPipeline.run`` 签名一致,
  便于 ``RAGAnswerPipeline`` 直接当作 ``retrieval_pipeline`` 传入(鸭子类型)。
"""
from rag.backends.base import RAGBackend, RAGBackendError
from rag.backends.local_backend import LocalRAGBackend

__all__ = ["RAGBackend", "RAGBackendError", "LocalRAGBackend"]
