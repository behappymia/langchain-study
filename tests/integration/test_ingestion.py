"""End-to-end document registration and indexing tests."""

from pathlib import Path

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding, Embeddings

from app.core.config import Settings
from app.core.errors import DocumentIngestionError, DuplicateDocumentError
from app.domain.models import DocumentStatus
from app.infrastructure.resources import create_resources
from app.services.ingestion import IngestionService
from tests.pdf_factory import text_pdf


@pytest.mark.asyncio
async def test_register_index_reindex_and_delete_document(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    async with create_resources(settings) as resources:
        service = IngestionService(
            resources=resources,
            embeddings=DeterministicFakeEmbedding(size=16),
            settings=settings,
        )
        content = (
            b"# Persistence\n\nLangGraph stores checkpoints.\n\n"
            b"## Recovery\n\nA thread can resume from its latest checkpoint."
        )

        pending = await service.register(
            original_name="guide.md",
            declared_media_type="text/markdown",
            content=content,
        )
        assert pending.status is DocumentStatus.PENDING
        assert await resources.files.read(pending.storage_path) == content

        ready = await service.index(pending.id)
        stored_vectors = resources.chroma.collection.get(
            where={"document_id": pending.id},
            include=["metadatas", "documents"],
        )
        assert ready.status is DocumentStatus.READY
        assert ready.chunk_count >= 2
        assert stored_vectors["ids"] == [
            f"{pending.id}:{index}" for index in range(ready.chunk_count)
        ]
        assert stored_vectors["metadatas"] is not None
        assert stored_vectors["metadatas"][0]["section"] == "Persistence"

        reindexed = await service.reindex(pending.id)
        assert reindexed.status is DocumentStatus.READY
        assert reindexed.chunk_count == ready.chunk_count
        assert resources.chroma.collection.count() == ready.chunk_count

        with pytest.raises(DuplicateDocumentError) as duplicate:
            await service.register(
                original_name="copy.md",
                declared_media_type="text/markdown",
                content=content,
            )
        assert duplicate.value.existing_document_id == pending.id

        await service.delete(pending.id)
        assert await resources.documents.get(pending.id) is None
        assert resources.chroma.collection.count() == 0
        assert not resources.files.resolve(pending.storage_path).exists()


@pytest.mark.asyncio
async def test_partial_embedding_failure_rolls_back_vectors(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    async with create_resources(settings) as resources:
        service = IngestionService(
            resources=resources,
            embeddings=FailOnSecondBatchEmbeddings(),
            settings=settings,
        )
        pending = await service.register(
            original_name="long.txt",
            declared_media_type="text/plain",
            content=(("A" * 90 + "\n\n") * 5).encode(),
        )

        with pytest.raises(DocumentIngestionError, match="embedding failed"):
            await service.index(pending.id)

        failed = await resources.documents.require(pending.id)
        assert failed.status is DocumentStatus.FAILED
        assert failed.chunk_count == 0
        assert failed.error_message is not None
        assert "embedding failed" in failed.error_message
        assert resources.chroma.collection.count() == 0
        assert resources.files.resolve(failed.storage_path).exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("file_name", "media_type", "content", "locator_key", "locator_value"),
    [
        ("notes.txt", "text/plain", b"First paragraph.\n\nSecond paragraph.", "paragraph", 1),
        ("guide.pdf", "application/pdf", text_pdf("PDF ingestion content"), "page", 1),
    ],
)
async def test_txt_and_pdf_complete_ingestion(
    tmp_path: Path,
    file_name: str,
    media_type: str,
    content: bytes,
    locator_key: str,
    locator_value: int,
) -> None:
    settings = _settings(tmp_path)
    async with create_resources(settings) as resources:
        service = IngestionService(
            resources=resources,
            embeddings=DeterministicFakeEmbedding(size=16),
            settings=settings,
        )

        ready = await service.ingest(
            original_name=file_name,
            declared_media_type=media_type,
            content=content,
        )
        stored = resources.chroma.collection.get(
            where={"document_id": ready.id},
            include=["metadatas"],
        )

        assert ready.status is DocumentStatus.READY
        assert ready.chunk_count >= 1
        assert stored["metadatas"] is not None
        assert stored["metadatas"][0][locator_key] == locator_value


class FailOnSecondBatchEmbeddings(Embeddings):
    def __init__(self) -> None:
        self.calls = 0

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.calls == 2:
            raise RuntimeError("embedding failed on second batch")
        return [[float(len(text)), 1.0, 0.0, 0.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text)), 1.0, 0.0, 0.0]


def _settings(tmp_path: Path) -> Settings:
    return Settings.model_validate(
        {
            "app_env": "test",
            "app_data_dir": tmp_path,
            "app_database_path": tmp_path / "app.db",
            "app_checkpoint_database_path": tmp_path / "checkpoints.db",
            "chroma_persist_directory": tmp_path / "chroma",
            "chroma_collection": "ingestion_test",
            "ingestion_chunk_size": 100,
            "ingestion_chunk_overlap": 10,
            "ingestion_embedding_batch_size": 1,
            "ingestion_max_pdf_pages": 10,
        }
    )
