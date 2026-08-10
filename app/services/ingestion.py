"""Document registration, parsing, chunking, embedding, and rollback orchestration."""

from collections.abc import Sequence
from functools import partial
from uuid import uuid4

import anyio
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import Settings
from app.core.errors import DocumentIngestionError, DuplicateDocumentError
from app.domain.models import DocumentRecord, DocumentStatus, ValidatedUpload
from app.infrastructure.loaders import load_documents
from app.infrastructure.resources import ApplicationResources
from app.services.document_validation import validate_upload


class IngestionService:
    """Coordinate one document across files, metadata, parsing, and vectors."""

    def __init__(
        self,
        *,
        resources: ApplicationResources,
        embeddings: Embeddings,
        settings: Settings,
    ) -> None:
        self.resources = resources
        self.embeddings = embeddings
        self.settings = settings
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.ingestion_chunk_size,
            chunk_overlap=settings.ingestion_chunk_overlap,
            separators=["\n\n", "\n", "。", ". ", " ", ""],
        )

    async def register(
        self,
        *,
        original_name: str,
        declared_media_type: str | None,
        content: bytes,
    ) -> DocumentRecord:
        """Validate and persist an original file with pending status."""

        upload = validate_upload(
            original_name=original_name,
            declared_media_type=declared_media_type,
            content=content,
            max_size_bytes=self.settings.app_max_upload_mb * 1024 * 1024,
        )
        existing = await self.resources.documents.get_by_hash(upload.sha256)
        if existing is not None:
            raise DuplicateDocumentError(upload.sha256, existing.id)

        document_id = str(uuid4())
        stored = await self.resources.files.save(document_id, upload.file_name, upload.content)
        try:
            return await self.resources.documents.create(
                document_id=document_id,
                name=upload.file_name,
                media_type=upload.media_type,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                storage_path=stored.relative_path,
            )
        except Exception:
            await self.resources.files.delete(stored.relative_path)
            raise

    async def index(self, document_id: str) -> DocumentRecord:
        """Build a complete vector index or leave the document failed and vector-free."""

        document = await self.resources.documents.require(document_id)
        await self.resources.documents.update_status(document_id, DocumentStatus.PROCESSING)
        try:
            await self.resources.chroma.delete_by_document_id(document_id)
            content = await self.resources.files.read(document.storage_path)
            upload = ValidatedUpload(
                file_name=document.name,
                media_type=document.media_type,
                content=content,
                sha256=document.sha256,
            )
            source_documents = await anyio.to_thread.run_sync(
                lambda: load_documents(
                    upload,
                    max_pdf_pages=self.settings.ingestion_max_pdf_pages,
                )
            )
            chunks, chunk_ids = self._build_chunks(document, source_documents)
            await self._add_chunks_in_batches(chunks, chunk_ids)
            return await self.resources.documents.update_status(
                document_id,
                DocumentStatus.READY,
                chunk_count=len(chunks),
            )
        except Exception as exc:
            await self.resources.chroma.delete_by_document_id(document_id)
            reason = _safe_failure_reason(exc)
            await self.resources.documents.update_status(
                document_id,
                DocumentStatus.FAILED,
                error_message=reason,
            )
            raise DocumentIngestionError(document_id, reason) from exc

    async def ingest(
        self,
        *,
        original_name: str,
        declared_media_type: str | None,
        content: bytes,
    ) -> DocumentRecord:
        """Convenience method for synchronous register-and-index callers."""

        pending = await self.register(
            original_name=original_name,
            declared_media_type=declared_media_type,
            content=content,
        )
        return await self.index(pending.id)

    async def reindex(self, document_id: str) -> DocumentRecord:
        return await self.index(document_id)

    async def delete(self, document_id: str) -> None:
        document = await self.resources.documents.require(document_id)
        await self.resources.documents.update_status(document_id, DocumentStatus.PROCESSING)
        await self.resources.chroma.delete_by_document_id(document_id)
        await self.resources.files.delete(document.storage_path)
        await self.resources.documents.delete(document_id)

    def _build_chunks(
        self,
        document: DocumentRecord,
        source_documents: Sequence[Document],
    ) -> tuple[list[Document], list[str]]:
        split_documents = self.splitter.split_documents(list(source_documents))
        if not split_documents:
            raise ValueError("document produced no chunks")

        chunks: list[Document] = []
        chunk_ids: list[str] = []
        for chunk_index, chunk in enumerate(split_documents):
            chunk_id = f"{document.id}:{chunk_index}"
            metadata = {
                key: value
                for key, value in chunk.metadata.items()
                if isinstance(value, str | int | float | bool)
            }
            metadata.update(
                {
                    "chunk_id": chunk_id,
                    "document_id": document.id,
                    "file_name": document.name,
                    "chunk_index": chunk_index,
                    "content_sha256": document.sha256,
                }
            )
            chunks.append(Document(page_content=chunk.page_content, metadata=metadata, id=chunk_id))
            chunk_ids.append(chunk_id)
        return chunks, chunk_ids

    async def _add_chunks_in_batches(
        self,
        chunks: Sequence[Document],
        chunk_ids: Sequence[str],
    ) -> None:
        vector_store = self.resources.chroma.as_langchain(self.embeddings)
        batch_size = self.settings.ingestion_embedding_batch_size
        for start in range(0, len(chunks), batch_size):
            batch_documents = list(chunks[start : start + batch_size])
            batch_ids = list(chunk_ids[start : start + batch_size])
            await anyio.to_thread.run_sync(
                partial(vector_store.add_documents, batch_documents, ids=batch_ids)
            )


def _safe_failure_reason(error: Exception) -> str:
    message = str(error).strip() or error.__class__.__name__
    return f"{error.__class__.__name__}: {message}"[:500]
