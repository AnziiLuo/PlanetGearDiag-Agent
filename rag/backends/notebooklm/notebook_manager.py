"""阶段六 b: NotebookLM Notebook 选/建管理。

策略:
- ``shared`` 模式: 用户提供 ``shared_name``,本模块负责"列表 → 找名字一致的 → 没有就建";
  返回的 ``notebook_id`` 落到 ``notebooklm_notebooks`` 表 (mode='shared'),
  下次直接命中。
- ``per_session`` 模式: 名字按 ``naming_pattern`` 渲染 (如 ``PGD-{session_id}``);
  本模块每个 session 第一次调用时新建,后续命中本地表。

注意事项:
- 远端 NotebookLM 可能被用户手工删过 → 本地表里有但远端没有,该种情况下:
  调 ``ensure_notebook`` 时尝试 ``client.list_notebooks()`` 比对,若不一致则重建并更新本地表。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from db.repositories.notebooklm_notebook_repository import NotebookLMNotebookRepository
from rag.backends.notebooklm.client import NotebookLMClient
from rag.backends.notebooklm.errors import NotebookLMError
from schemas.notebooklm_schema import NotebookLMNotebook


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class NotebookManager:
    """选 / 建 NotebookLM 笔记本的协调器。"""

    def __init__(
        self,
        *,
        client: NotebookLMClient,
        repo: NotebookLMNotebookRepository,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.client = client
        self.repo = repo
        cfg = config or {}
        self.mode: str = cfg.get("mode", "shared")
        self.shared_name: str = cfg.get("shared_name", "PlanetGearDiag-shared")
        # 适配 0.2.0:create_notebook / source add 在 CLI 不可用,只能复用网页端建好的
        # notebook。yaml 给定 ``shared_notebook_id`` 时,本管理器直接吞这个 ID,
        # 不再调 create,也不强制 list 校验(列表失败也允许继续)。
        self.shared_notebook_id: str | None = cfg.get("shared_notebook_id")
        self.naming_pattern: str = cfg.get("naming_pattern", "PGD-{session_id}")
        self.auto_cleanup_days: int = int(cfg.get("auto_cleanup_days", 30))

    # ------------------------------------------------------------------
    def ensure_notebook(self, *, session_id: str | None = None) -> NotebookLMNotebook:
        """获取(或创建)当前生效的 notebook。"""
        if self.shared_notebook_id:
            return self._ensure_external_shared()
        if self.mode == "per_session":
            if not session_id:
                raise ValueError("per_session mode requires session_id")
            return self._ensure_per_session(session_id)
        return self._ensure_shared()

    # ------------------------------------------------------------------
    def _ensure_external_shared(self) -> NotebookLMNotebook:
        """``shared_notebook_id`` 已在 yaml 给定 —— 直接信任并落本地表(若未存)。

        立场:网页端建好的 notebook,我们没法也不需要通过 CLI 创建;只把它登记到
        ``notebooklm_notebooks`` 表里,方便后续 chat / cache 用同一个 ID 引用。
        本地已有就更新名字,没有就插一条。
        """
        nb_id = str(self.shared_notebook_id)
        existing = self.repo.get(nb_id)
        if existing is not None:
            return existing
        return self.repo.create(
            NotebookLMNotebook(
                notebook_id=nb_id,
                name=self.shared_name,
                mode="shared",
                session_id=None,
                source_count=0,
                created_at=_utcnow_naive(),
            )
        )

    def _ensure_shared(self) -> NotebookLMNotebook:
        existing = self.repo.get_shared(self.shared_name)
        if existing is not None and self._exists_remote(existing.notebook_id):
            return existing
        # 本地缺失或远端已删 → 调 client 创建并写本地
        if existing is not None and not self._exists_remote(existing.notebook_id):
            self.repo.delete(existing.notebook_id)
        notebook_payload = self.client.create_notebook(self.shared_name)
        return self.repo.create(
            NotebookLMNotebook(
                notebook_id=str(notebook_payload["notebook_id"]),
                name=self.shared_name,
                mode="shared",
                session_id=None,
                source_count=0,
                created_at=_utcnow_naive(),
            )
        )

    def _ensure_per_session(self, session_id: str) -> NotebookLMNotebook:
        existing = self.repo.get_by_session(session_id)
        if existing is not None and self._exists_remote(existing.notebook_id):
            return existing
        if existing is not None:
            self.repo.delete(existing.notebook_id)
        name = self.naming_pattern.format(session_id=session_id)
        payload = self.client.create_notebook(name)
        ttl = _utcnow_naive() + timedelta(days=self.auto_cleanup_days)
        return self.repo.create(
            NotebookLMNotebook(
                notebook_id=str(payload["notebook_id"]),
                name=name,
                mode="per_session",
                session_id=session_id,
                source_count=0,
                created_at=_utcnow_naive(),
                ttl_expires_at=ttl,
            )
        )

    def _exists_remote(self, notebook_id: str) -> bool:
        try:
            remote = self.client.list_notebooks()
        except NotebookLMError:
            # 列表失败时假设存在,避免反复建新 notebook;失败语义由调用方再次确认。
            return True
        return any(str(item.get("id") or item.get("notebook_id")) == notebook_id for item in remote)
