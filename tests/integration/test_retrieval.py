"""Scoped Chroma retrieval integration tests."""

from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from app.core.config import Settings
from app.core.errors import RetrievalError
from app.infrastructure.resources import create_resources
from app.services.retrieval import RetrievalService


@pytest.mark.asyncio
async def test_retrieve_filters_documents_deduplicates_and_fetches_by_id(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    embeddings = KeywordEmbeddings()
    async with create_resources(settings) as resources:
        vector_store = resources.chroma.as_langchain(embeddings)
        vector_store.add_documents(
            [
                _document("Apple retrieval evidence.", "doc-a", "apple.md", 0),
                _document("Apple retrieval evidence.", "doc-a", "apple.md", 1),
                _document("Banana checkpoint evidence.", "doc-b", "banana.pdf", 0, page=4),
            ],
            ids=["doc-a:0", "doc-a:1", "doc-b:0"],
        )
        service = RetrievalService(resources=resources, embeddings=embeddings, settings=settings)

        unscoped = await service.retrieve("apple", fetch_k=3, top_k=3)
        scoped = await service.retrieve("apple", document_ids=["doc-b"])
        restored = await service.get_by_chunk_ids(["doc-b:0", "missing", "doc-a:0"])

        assert unscoped.chunks[0].document_id == "doc-a"
        assert [chunk.chunk_id for chunk in unscoped.chunks].count("doc-a:0") <= 1
        assert len([chunk for chunk in unscoped.chunks if chunk.document_id == "doc-a"]) == 1
        assert {chunk.document_id for chunk in scoped.chunks} == {"doc-b"}
        assert [chunk.chunk_id for chunk in restored] == ["doc-b:0", "doc-a:0"]
        assert restored[0].page == 4


@pytest.mark.asyncio
async def test_comparison_retrieves_each_document_independently(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    embeddings = KeywordEmbeddings()
    async with create_resources(settings) as resources:
        resources.chroma.as_langchain(embeddings).add_documents(
            [
                _document("Apple policy.", "doc-a", "a.md", 0),
                _document("Banana policy.", "doc-b", "b.md", 0),
            ],
            ids=["doc-a:0", "doc-b:0"],
        )
        service = RetrievalService(resources=resources, embeddings=embeddings, settings=settings)

        results = await service.retrieve_for_comparison(
            "compare policies",
            ["doc-a", "doc-b", "doc-a"],
            per_document_k=1,
        )

        assert list(results) == ["doc-a", "doc-b"]
        assert {chunk.document_id for chunk in results["doc-a"].chunks} == {"doc-a"}
        assert {chunk.document_id for chunk in results["doc-b"].chunks} == {"doc-b"}


@pytest.mark.asyncio
async def test_retrieval_rejects_invalid_requests(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    async with create_resources(settings) as resources:
        service = RetrievalService(
            resources=resources,
            embeddings=KeywordEmbeddings(),
            settings=settings,
        )

        with pytest.raises(RetrievalError, match="cannot be empty"):
            await service.retrieve("  ")
        with pytest.raises(RetrievalError, match="at least two"):
            await service.retrieve_for_comparison("query", ["doc-a"])


class KeywordEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    @staticmethod
    def _embed(text: str) -> list[float]:
        lowered = text.lower()
        return [
            1.0 + float(lowered.count("apple")),
            1.0 + float(lowered.count("banana")),
            1.0 + float(lowered.count("policy")),
        ]


def _document(
    content: str,
    document_id: str,
    file_name: str,
    chunk_index: int,
    *,
    page: int | None = None,
) -> Document:
    metadata: dict[str, str | int] = {
        "chunk_id": f"{document_id}:{chunk_index}",
        "document_id": document_id,
        "file_name": file_name,
        "chunk_index": chunk_index,
        "content_sha256": "sha256",
    }
    if page is not None:
        metadata["page"] = page
    return Document(page_content=content, metadata=metadata)


def _settings(tmp_path: Path) -> Settings:
    return Settings.model_validate(
        {
            "app_env": "test",
            "app_data_dir": tmp_path,
            "app_database_path": tmp_path / "app.db",
            "app_checkpoint_database_path": tmp_path / "checkpoints.db",
            "chroma_persist_directory": tmp_path / "chroma",
            "chroma_collection": "retrieval_test",
            "retrieval_fetch_k": 3,
            "retrieval_top_k": 2,
        }
    )
