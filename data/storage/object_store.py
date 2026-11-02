from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class ObjectStore(ABC):
    @abstractmethod
    def save_file(self, src_path: Path, dest_rel_path: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def resolve_uri(self, uri: str) -> Path:
        raise NotImplementedError
