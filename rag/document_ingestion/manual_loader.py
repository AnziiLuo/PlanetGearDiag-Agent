from __future__ import annotations

from pathlib import Path

from rag.document_ingestion.document_loader import BaseDocumentLoader, LoadedDocument
from rag.document_ingestion.markdown_loader import MarkdownLoader


class ManualLoader(BaseDocumentLoader):
    """Equipment manuals are typically markdown / text dumps.

    This loader is a thin wrapper over markdown loading but stamps the
    metadata with ``document_type=manual`` so downstream stages know to build
    ManualCard instead of PaperCard.
    """

    def __init__(self) -> None:
        self._markdown = MarkdownLoader()

    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() in {".md", ".markdown", ".txt"}

    def load(self, path: Path) -> LoadedDocument:
        if path.suffix.lower() == ".txt":
            text = path.read_text(encoding="utf-8", errors="ignore")
            doc = LoadedDocument(text=text, metadata={"filename": path.name})
        else:
            doc = self._markdown.load(path)
        doc.metadata = {**doc.metadata, "document_type": "manual"}
        return doc
