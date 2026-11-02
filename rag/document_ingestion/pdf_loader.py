from __future__ import annotations

from pathlib import Path

from rag.document_ingestion.document_loader import BaseDocumentLoader, LoadedDocument


class PDFLoader(BaseDocumentLoader):
    """Lightweight PDF loader.

    Uses pypdf when available; otherwise gracefully degrades to a placeholder
    so the rest of the pipeline can still mark the document as ``failed``.
    """

    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() == ".pdf"

    def load(self, path: Path) -> LoadedDocument:
        try:
            from pypdf import PdfReader  # type: ignore
        except Exception:
            return LoadedDocument(
                text="",
                metadata={
                    "filename": path.name,
                    "page_count": 0,
                    "parse_warning": "pypdf_not_available_extract_text_failed",
                },
                pages=[],
            )

        try:
            reader = PdfReader(str(path))
        except Exception as exc:
            return LoadedDocument(
                text="",
                metadata={
                    "filename": path.name,
                    "page_count": 0,
                    "parse_warning": f"pdf_read_failed:{exc}",
                },
                pages=[],
            )

        pages: list[dict] = []
        text_segments: list[str] = []
        for idx, page in enumerate(reader.pages):
            try:
                page_text = page.extract_text() or ""
            except Exception:
                page_text = ""
            pages.append({"page_number": idx + 1, "text": page_text})
            if page_text:
                text_segments.append(page_text)

        return LoadedDocument(
            text="\n\n".join(text_segments),
            metadata={
                "filename": path.name,
                "page_count": len(reader.pages),
            },
            pages=pages,
        )
