from __future__ import annotations

from db.repositories.chunk_repository import ChunkRepository
from db.repositories.document_repository import DocumentRepository
from db.repositories.knowledge_card_repository import KnowledgeCardRepository
from rag.knowledge_cards.card_builder import KnowledgeCardBuilder


class CardBuildPipeline:
    """Re-build cards for an already-ingested document.

    Used by the API endpoint ``POST /api/knowledge-cards/build/{document_id}``
    when curators add metadata after the initial ingest.
    """

    def __init__(
        self,
        *,
        document_repo: DocumentRepository,
        chunk_repo: ChunkRepository,
        card_repo: KnowledgeCardRepository,
        card_builder: KnowledgeCardBuilder | None = None,
    ) -> None:
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.card_repo = card_repo
        self.card_builder = card_builder or KnowledgeCardBuilder()

    def run(self, document_id: str) -> tuple[list, list[str]]:
        document = self.document_repo.get(document_id)
        if document is None:
            return [], [f"document_not_found:{document_id}"]
        chunks = self.chunk_repo.list_by_document(document_id)
        cards, warnings = self.card_builder.build_cards_for_document(document, chunks)
        if cards:
            self.card_repo.create_many(cards)
        return cards, warnings
