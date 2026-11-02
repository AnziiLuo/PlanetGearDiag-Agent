from __future__ import annotations

from pathlib import Path

from rag.document_ingestion.document_loader import BaseDocumentLoader, LoadedDocument


class MarkdownLoader(BaseDocumentLoader):
    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() in {".md", ".markdown"}

    def load(self, path: Path) -> LoadedDocument:
        text = path.read_text(encoding="utf-8")
        return LoadedDocument(
            text=text,
            metadata={"filename": path.name},
        )
