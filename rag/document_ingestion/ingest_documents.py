from __future__ import annotations

import hashlib
from pathlib import Path

from core.ids import new_document_id
from schemas.document_schema import DocumentMetadata, DocumentRecord
from rag.document_ingestion.case_record_loader import CaseRecordLoader
from rag.document_ingestion.docx_loader import DocxLoader
from rag.document_ingestion.document_loader import BaseDocumentLoader, LoadedDocument
from rag.document_ingestion.html_loader import HtmlLoader
from rag.document_ingestion.manual_loader import ManualLoader
from rag.document_ingestion.markdown_loader import MarkdownLoader
from rag.document_ingestion.metadata_normalizer import MetadataNormalizer
from rag.document_ingestion.pdf_loader import PDFLoader

from datetime import datetime, timezone


_DEFAULT_LOADERS: list[BaseDocumentLoader] = [
    PDFLoader(),
    DocxLoader(),
    HtmlLoader(),
    CaseRecordLoader(),
    MarkdownLoader(),
    ManualLoader(),
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class DocumentIngestService:
    """High-level service that turns a path into a (record, loaded) pair.

    Stops at "loaded into memory + DocumentRecord built". Persistence is the
    caller's job. This keeps the loaders independent of the database layer.
    """

    def __init__(
        self,
        loaders: list[BaseDocumentLoader] | None = None,
        normalizer: MetadataNormalizer | None = None,
    ) -> None:
        self.loaders = loaders or _DEFAULT_LOADERS
        self.normalizer = normalizer or MetadataNormalizer()

    def ingest_path(self, path: Path, raw_metadata: dict | None = None) -> tuple[DocumentRecord, LoadedDocument]:
        loader = self._pick_loader(path)
        if loader is None:
            raise ValueError(f"unsupported document format: {path.suffix}")
        loaded = loader.load(path)
        merged_metadata = {**loaded.metadata, **(raw_metadata or {})}
        document_metadata = self.normalizer.normalize(merged_metadata)
        document_type = document_metadata.document_type or "unknown"
        if document_type == "unknown" and isinstance(loaded.metadata.get("document_type"), str):
            document_type = loaded.metadata["document_type"]  # type: ignore[assignment]
        file_hash = self._hash_file(path)
        record = DocumentRecord(
            document_id=new_document_id(),
            filename=path.name,
            file_uri=str(path.resolve()),
            file_hash=file_hash,
            document_type=document_type,  # type: ignore[arg-type]
            metadata=document_metadata,
            parse_status="parsed" if loaded.text else "failed",
            chunk_status="pending",
            embedding_status="pending",
            page_count=int(loaded.metadata.get("page_count")) if loaded.metadata.get("page_count") else None,
            created_at=_utcnow(),
        )
        return record, loaded

    def ingest_text(
        self,
        *,
        filename: str,
        text: str,
        raw_metadata: dict | None = None,
        document_type: str = "unknown",
    ) -> tuple[DocumentRecord, LoadedDocument]:
        normalized = self.normalizer.normalize(raw_metadata or {})
        record = DocumentRecord(
            document_id=new_document_id(),
            filename=filename,
            file_uri=f"memory://{filename}",
            file_hash=self._hash_text(text),
            document_type=document_type,  # type: ignore[arg-type]
            metadata=normalized.model_copy(update={"document_type": document_type}) if document_type else normalized,
            parse_status="parsed" if text else "failed",
            chunk_status="pending",
            embedding_status="pending",
            created_at=_utcnow(),
        )
        loaded_metadata: dict = {"filename": filename}
        if raw_metadata and isinstance(raw_metadata.get("case_record"), dict):
            loaded_metadata["case_record"] = raw_metadata["case_record"]
        loaded = LoadedDocument(text=text, metadata=loaded_metadata)
        return record, loaded

    def _pick_loader(self, path: Path) -> BaseDocumentLoader | None:
        for loader in self.loaders:
            try:
                if loader.can_load(path):
                    return loader
            except Exception:
                continue
        return None

    @staticmethod
    def _hash_file(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()

    @staticmethod
    def _hash_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
