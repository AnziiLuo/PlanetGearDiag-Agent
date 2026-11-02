from __future__ import annotations

import hashlib
from collections import OrderedDict


class EmbeddingCache:
    """Tiny in-process LRU cache keyed by (provider, model, text-hash)."""

    def __init__(self, max_entries: int = 1024) -> None:
        self.max_entries = max(1, int(max_entries))
        self._store: OrderedDict[str, list[float]] = OrderedDict()

    def get(self, provider: str, model: str, text: str) -> list[float] | None:
        key = self._key(provider, model, text)
        value = self._store.get(key)
        if value is not None:
            self._store.move_to_end(key)
        return value

    def set(self, provider: str, model: str, text: str, embedding: list[float]) -> None:
        key = self._key(provider, model, text)
        self._store[key] = list(embedding)
        self._store.move_to_end(key)
        while len(self._store) > self.max_entries:
            self._store.popitem(last=False)

    @staticmethod
    def _key(provider: str, model: str, text: str) -> str:
        digest = hashlib.sha1((text or "").encode("utf-8", errors="ignore")).hexdigest()
        return f"{provider}:{model}:{digest}"
