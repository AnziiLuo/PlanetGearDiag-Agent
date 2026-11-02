from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class LoadedDocument:
    text: str
    metadata: dict
    pages: list[dict] = field(default_factory=list)


class BaseDocumentLoader(ABC):
    @abstractmethod
    def can_load(self, path: Path) -> bool:
        raise NotImplementedError

    @abstractmethod
    def load(self, path: Path) -> LoadedDocument:
        raise NotImplementedError
