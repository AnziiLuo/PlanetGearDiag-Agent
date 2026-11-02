from __future__ import annotations

import re
from pathlib import Path

from rag.document_ingestion.document_loader import BaseDocumentLoader, LoadedDocument


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


class HtmlLoader(BaseDocumentLoader):
    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() in {".html", ".htm"}

    def load(self, path: Path) -> LoadedDocument:
        raw = path.read_text(encoding="utf-8", errors="ignore")
        without_tags = _TAG_RE.sub(" ", raw)
        normalized = _WS_RE.sub(" ", without_tags).strip()
        return LoadedDocument(
            text=normalized,
            metadata={"filename": path.name},
        )
