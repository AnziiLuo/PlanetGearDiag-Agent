from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from db.repositories.notebooklm_chat_repository import NotebookLMChatRepository
from db.repositories.notebooklm_notebook_repository import NotebookLMNotebookRepository
from db.repositories.notebooklm_source_repository import NotebookLMSourceRepository
from rag.factory import RAGFactory


class FakeNotebookLMClient:
    def __init__(self, *_args, **_kwargs):
        self.deleted_source_ids: list[str] = []

    def diagnose(self) -> dict:
        return {"ok": True, "transport": "cli"}

    def list_notebooks(self) -> list[dict]:
        return []

    def create_notebook(self, name: str) -> dict:
        return {"notebook_id": f"nb_{name}"}

    def add_file_source(self, notebook_id: str, file_path: Path) -> dict:
        return {"source_id": f"src_{notebook_id}_{file_path.stem}"}

    def add_text_source(self, notebook_id: str, title: str, text: str) -> dict:
        return {"source_id": f"src_{notebook_id}_{title.replace('.', '_')}"}

    def get_source_summary(self, source_id: str) -> str:
        return f"summary:{source_id}"

    def send_chat(self, notebook_id: str, query: str, source_ids: list[str]) -> dict:
        return {
            "text": f"Answer for {query} [1]",
            "threadId": f"thread_{notebook_id}",
            "citations": [{"index": 1, "source_id": source_ids[0]}],
        }

    def delete_source(self, source_id: str) -> bool:
        self.deleted_source_ids.append(source_id)
        return True


@pytest.fixture()
def notebooklm_factory_builder():
    def _build_notebooklm_factory(db_session):
        return RAGFactory(
            db_session,
            rag_config={"rag": {"backend": {"type": "notebooklm"}}},
            notebooklm_factory=lambda db, rag_config: __import__(
                "rag.backends.notebooklm.factory", fromlist=["build_notebooklm_backend"]
            ).build_notebooklm_backend(
                db=db,
                rag_config=rag_config,
                notebooklm_config={
                    "notebooklm": {
                        "consent": True,
                        "enabled": True,
                        "cli": {},
                        "notebook_strategy": {"mode": "shared", "shared_name": "test-shared"},
                        "retrieval": {
                            "answer_segment_strategy": "by_paragraph",
                            "max_pseudo_chunks_per_answer": 4,
                            "granularity_warning": True,
                        },
                        "cache": {"ttl_hours": 24, "max_entries": 32},
                    }
                },
                client=FakeNotebookLMClient(),
            ),
        )

    return _build_notebooklm_factory


def test_notebooklm_backend_ingest_search_and_delete(db_session, notebooklm_factory_builder):
    factory = notebooklm_factory_builder(db_session)

    ingest = factory.ingest_pipeline.run_text(
        filename="paper.md",
        text="Envelope spectrum is useful under some conditions.",
        raw_metadata={
            "title": "NotebookLM paper",
            "asset_types": ["planetary_gearbox"],
            "methods": ["envelope_spectrum"],
        },
        document_type="paper",
    )
    assert ingest.backend_name == "notebooklm"
    assert ingest.extra["notebook_id"]
    assert ingest.extra["source_id"]

    result = factory.retrieval_pipeline.run(
        purpose="method_applicability",
        query_text="When should I use envelope spectrum?",
        session_context={"asset_type": "planetary_gearbox"},
        session_id="DS_notebooklm",
    )
    assert result.items
    assert "granularity=source" in result.warnings

    notebook_repo = NotebookLMNotebookRepository(db_session)
    source_repo = NotebookLMSourceRepository(db_session)
    chat_repo = NotebookLMChatRepository(db_session)
    assert notebook_repo.list_all()
    notebook = notebook_repo.list_all()[0]
    assert source_repo.list_by_notebook(notebook.notebook_id)
    assert chat_repo.list_by_session("DS_notebooklm")

    deleted = factory.backend.delete_document(ingest.document.document_id)
    assert deleted is True
    assert factory.document_repo.get(ingest.document.document_id) is None


def test_notebooklm_api_health_and_listing(db_session, monkeypatch, notebooklm_factory_builder):
    monkeypatch.setattr("app.api.routes_notebooklm.RAGFactory", lambda db: notebooklm_factory_builder(db))
    monkeypatch.setattr("app.api.routes_documents.RAGFactory", lambda db: notebooklm_factory_builder(db))
    monkeypatch.setattr("app.api.routes_rag.RAGFactory", lambda db: notebooklm_factory_builder(db))

    client = TestClient(app)
    ingest = client.post(
        "/api/documents/ingest_text",
        json={
            "filename": "api.md",
            "text": "NotebookLM-backed ingestion text.",
            "metadata": {"title": "API notebook", "asset_types": ["planetary_gearbox"]},
            "document_type": "paper",
        },
    )
    assert ingest.status_code == 200, ingest.text
    assert ingest.json()["backend"] == "notebooklm"

    search = client.post(
        "/api/rag/search",
        json={
            "purpose": "general_literature",
            "query_text": "NotebookLM-backed ingestion text",
            "top_k": 3,
            "session_id": "DS_api_notebooklm",
        },
    )
    assert search.status_code == 200, search.text
    assert search.json()["backend"] == "notebooklm"

    health = client.get("/api/notebooklm/health")
    assert health.status_code == 200, health.text
    assert health.json()["backend"] == "notebooklm"

    notebooks = client.get("/api/notebooklm/notebooks")
    assert notebooks.status_code == 200, notebooks.text
    notebook_id = notebooks.json()["notebooks"][0]["notebook_id"]

    sources = client.get(f"/api/notebooklm/sources?notebook_id={notebook_id}")
    assert sources.status_code == 200, sources.text
    assert len(sources.json()["sources"]) == 1

    chats = client.get(f"/api/notebooklm/chats?session_id=DS_api_notebooklm")
    assert chats.status_code == 200, chats.text
    assert len(chats.json()["chats"]) == 1
