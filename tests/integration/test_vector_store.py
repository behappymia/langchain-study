"""Local persistent Chroma integration tests."""

from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

from app.infrastructure.vector_store import ChromaResource


@pytest.mark.asyncio
async def test_chroma_langchain_adapter_and_document_deletion(tmp_path: Path) -> None:
    resource = ChromaResource(tmp_path / "chroma", "test_chunks")
    embeddings = DeterministicFakeEmbedding(size=16)
    await resource.initialize()
    try:
        vector_store = resource.as_langchain(embeddings)
        vector_store.add_documents(
            [
                Document(page_content="alpha persistence", metadata={"document_id": "doc-a"}),
                Document(page_content="beta retrieval", metadata={"document_id": "doc-b"}),
            ],
            ids=["doc-a:0", "doc-b:0"],
        )

        results = vector_store.similarity_search("alpha persistence", k=1)
        assert results[0].page_content == "alpha persistence"
        assert await resource.heartbeat() > 0
        assert await resource.delete_by_document_id("doc-a") == 1
        assert vector_store.get(ids=["doc-a:0"])["ids"] == []
    finally:
        await resource.close()

    restored_resource = ChromaResource(tmp_path / "chroma", "test_chunks")
    await restored_resource.initialize()
    try:
        restored_store = restored_resource.as_langchain(embeddings)
        assert restored_store.get(ids=["doc-b:0"])["ids"] == ["doc-b:0"]
    finally:
        await restored_resource.close()
