""" NotebookLM chat 答案的轻量缓存。

立场:
- NotebookLM 调用慢且有配额限制,同一 query+source_ids 在短时间内复用很常见;
- 默认内存 LRU + TTL,够阶段六 b 使用;
- ``backend=sqlite`` 留扩展位 (本步骤不实现)。

key 设计:
- ``key = sha256(query_text + sorted(source_ids) + extra_salt)``;
- ``max_entries`` / ``ttl_hours`` 由 ``configs/notebooklm.yaml::cache`` 控制。
"""
from __future__ import annotations

import hashlib
import time
from collections import OrderedDict
from typing import Any


class AnswerCache:
    """OrderedDict + TTL 的简单缓存。"""

    def __init__(self, *, max_entries: int = 1000, ttl_seconds: int = 24 * 3600) -> None:
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    @staticmethod
    def make_key(*, query_text: str, source_ids: list[str], extra: str = "") -> str:
        h = hashlib.sha256()
        h.update(query_text.strip().encode())
        for sid in sorted(source_ids):
            h.update(b"|")
            h.update(sid.encode())
        if extra:
            h.update(b"|")
            h.update(extra.encode())
        return h.hexdigest()

    def get(self, key: str) -> Any | None:
        record = self._store.get(key)
        if record is None:
            return None
        ts, value = record
        if (time.time() - ts) > self.ttl_seconds:
            # 过期惰性清理
            self._store.pop(key, None)
            return None
        # LRU: 命中后 move to end
        self._store.move_to_end(key)
        return value

    def set(self, key: str, value: Any) -> None:
        self._store[key] = (time.time(), value)
        self._store.move_to_end(key)
        while len(self._store) > self.max_entries:
            self._store.popitem(last=False)

    def invalidate(self) -> None:
        self._store.clear()

    def __len__(self) -> int:
        return len(self._store)
