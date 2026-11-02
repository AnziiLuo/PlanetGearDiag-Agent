from __future__ import annotations

from pathlib import Path

from rag.document_ingestion.document_loader import BaseDocumentLoader, LoadedDocument


class DocxLoader(BaseDocumentLoader):
    """Loads .docx files using python-docx if available."""

    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() == ".docx"

    def load(self, path: Path) -> LoadedDocument:
        try:
            import docx  # type: ignore
        except Exception:
            return LoadedDocument(
                text="",
                metadata={
                    "filename": path.name,
                    "parse_warning": "python_docx_not_available",
                },
            )

        try:
            doc = docx.Document(str(path))
        except Exception as exc:
            return LoadedDocument(
                text="",
                metadata={
                    "filename": path.name,
                    "parse_warning": f"docx_read_failed:{exc}",
                },
            )

        paragraphs = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
        return LoadedDocument(
            text="\n\n".join(paragraphs),
            metadata={"filename": path.name},
        )
