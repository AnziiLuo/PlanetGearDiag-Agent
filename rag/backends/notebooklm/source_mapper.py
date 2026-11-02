"""阶段六 b: ``document_id`` ↔ NotebookLM ``source_id`` 双向映射 + metadata 过滤。

关键作用:
1. 接入文件后调用 ``bind`` 把 doc/source 关系写库;
2. retrieve 时调用 ``filter_sources_by_metadata`` 把符合当前 session asset_type/method
   的 source_ids 挑出来送给 NotebookLM (NotebookLM 自家不支持 metadata 过滤);
3. 通过 ``unbind`` / ``unbind_by_document`` 清理关系。
"""
from __future__ import annotations

from typing import Iterable

from db.repositories.document_repository import DocumentRepository
from db.repositories.notebooklm_source_repository import NotebookLMSourceRepository
from schemas.notebooklm_schema import NotebookLMSource


class SourceMapper:
    """document ↔ source 双向映射 + metadata 过滤。"""

    def __init__(
        self,
        *,
        document_repo: DocumentRepository,
        source_repo: NotebookLMSourceRepository,
    ) -> None:
        self.document_repo = document_repo
        self.source_repo = source_repo

    # ------------------------------------------------------------------
    # 写
    # ------------------------------------------------------------------
    def bind(self, source: NotebookLMSource) -> NotebookLMSource:
        return self.source_repo.create(source)

    def unbind(self, source_id: str) -> bool:
        return self.source_repo.delete(source_id)

    def unbind_by_document(self, document_id: str) -> int:
        sources = self.source_repo.list_by_documents([document_id])
        for src in sources:
            self.source_repo.delete(src.source_id)
        return len(sources)

    # ------------------------------------------------------------------
    # 读
    # ------------------------------------------------------------------
    def get_source_for_document(self, document_id: str) -> NotebookLMSource | None:
        return self.source_repo.get_by_document(document_id)

    def list_sources(self, notebook_id: str) -> list[NotebookLMSource]:
        return self.source_repo.list_by_notebook(notebook_id)

    # ------------------------------------------------------------------
    # metadata 过滤
    # ------------------------------------------------------------------
    def filter_sources_by_metadata(
        self,
        notebook_id: str,
        *,
        session_context: dict | None,
        max_sources: int = 50,
    ) -> list[NotebookLMSource]:
        """根据 session 的 asset_type / methods / operating_conditions 过滤 source。

        阶段六规划 22.2 节强调"检索结果必须检查适用性",NotebookLM 不感知 metadata,
        所以这一步必须在 *我们* 这边完成 —— 把 session 不相关的 source 直接剔除,
        减少 NotebookLM chat 的"上下文噪声"。

        过滤策略 (软规则,匹配越多越靠前):
        - asset_type 必匹配 (强);
        - operating_condition 部分匹配 (软);
        - methods 部分匹配 (软)。
        """
        all_sources = self.source_repo.list_by_notebook(notebook_id)
        if not all_sources:
            return []
        ctx = session_context or {}
        target_asset = ctx.get("asset_type")
        speed_state = (ctx.get("quality_state") or {}).get("speed_condition")
        target_method = ctx.get("selected_skill_name")

        scored: list[tuple[float, NotebookLMSource]] = []
        for source in all_sources:
            doc = self.document_repo.get(source.document_id)
            if doc is None:
                continue
            asset_types = doc.metadata.asset_types or []
            operating_conditions = doc.metadata.operating_conditions or []
            methods = doc.metadata.methods or []

            # 强匹配: asset_type
            if target_asset and asset_types and target_asset not in asset_types:
                # 完全不沾边的资产类型,跳过
                if not any(t in {"rotating_machinery"} for t in asset_types):
                    continue

            score = 0.0
            if target_asset and target_asset in asset_types:
                score += 1.0
            if speed_state and speed_state in operating_conditions:
                score += 0.5
            if target_method and target_method in methods:
                score += 0.5
            scored.append((score, source))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [s for _, s in scored[:max_sources]]
