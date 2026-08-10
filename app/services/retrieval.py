"""Scoped Chroma retrieval, de-duplication, and evidence assessment."""

from collections.abc import Mapping, Sequence
from difflib import SequenceMatcher
from functools import partial
from typing import Any

import anyio
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from app.core.config import Settings
from app.core.errors import RetrievalError
from app.domain.models import EvidenceAssessment, RetrievalResult, RetrievedChunk
from app.infrastructure.resources import ApplicationResources


class RetrievalService:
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

    async def retrieve(
        self,
        query: str,
        *,
        document_ids: Sequence[str] | None = None,
        fetch_k: int | None = None,
        top_k: int | None = None,
    ) -> RetrievalResult:
        normalized_query = query.strip()
        if not normalized_query:
            raise RetrievalError("retrieval query cannot be empty")

        resolved_fetch_k = fetch_k or self.settings.retrieval_fetch_k
        resolved_top_k = top_k or self.settings.retrieval_top_k
        if resolved_top_k > resolved_fetch_k:
            raise RetrievalError("top_k cannot exceed fetch_k")

        document_filter = _build_document_filter(document_ids)
        vector_store = self.resources.chroma.as_langchain(self.embeddings)
        operation = partial(
            vector_store.similarity_search_with_score,
            normalized_query,
            k=resolved_fetch_k,
            filter=document_filter,
        )
        raw_results = await anyio.to_thread.run_sync(operation)
        candidates = [
            _chunk_from_document(document, distance=float(distance))
            for document, distance in raw_results
        ]
        chunks = _deduplicate_chunks(
            candidates,
            threshold=self.settings.retrieval_duplicate_threshold,
        )[:resolved_top_k]
        assessment = assess_evidence(
            chunks,
            min_results=self.settings.retrieval_min_results,
            max_distance=self.settings.retrieval_max_distance,
        )
        return RetrievalResult(
            query=normalized_query,
            chunks=tuple(chunks),
            assessment=assessment,
        )

    async def retrieve_for_comparison(
        self,
        query: str,
        document_ids: Sequence[str],
        *,
        per_document_k: int | None = None,
    ) -> dict[str, RetrievalResult]:
        unique_document_ids = list(dict.fromkeys(document_ids))
        if len(unique_document_ids) < 2:
            raise RetrievalError("comparison retrieval requires at least two documents")
        top_k = per_document_k or self.settings.retrieval_top_k
        fetch_k = max(top_k, self.settings.retrieval_fetch_k)
        results: dict[str, RetrievalResult] = {}
        for document_id in unique_document_ids:
            results[document_id] = await self.retrieve(
                query,
                document_ids=[document_id],
                fetch_k=fetch_k,
                top_k=top_k,
            )
        return results

    async def get_by_chunk_ids(self, chunk_ids: Sequence[str]) -> list[RetrievedChunk]:
        unique_ids = list(dict.fromkeys(chunk_ids))
        if not unique_ids:
            return []
        vector_store = self.resources.chroma.as_langchain(self.embeddings)
        result = await anyio.to_thread.run_sync(
            partial(
                vector_store.get,
                ids=unique_ids,
                include=["documents", "metadatas"],
            )
        )
        documents = result.get("documents") or []
        metadatas = result.get("metadatas") or []
        returned_ids = result.get("ids") or []
        by_id: dict[str, RetrievedChunk] = {}
        for chunk_id, content, metadata in zip(
            returned_ids,
            documents,
            metadatas,
            strict=True,
        ):
            document = Document(
                id=chunk_id,
                page_content=content or "",
                metadata=metadata or {},
            )
            by_id[chunk_id] = _chunk_from_document(document, distance=None)
        return [by_id[chunk_id] for chunk_id in unique_ids if chunk_id in by_id]


def assess_evidence(
    chunks: Sequence[RetrievedChunk],
    *,
    min_results: int,
    max_distance: float | None,
) -> EvidenceAssessment:
    distances = [chunk.distance for chunk in chunks if chunk.distance is not None]
    best_distance = min(distances) if distances else None
    if len(chunks) < min_results:
        return EvidenceAssessment(
            sufficient=False,
            reason=f"only {len(chunks)} result(s); at least {min_results} required",
            result_count=len(chunks),
            best_distance=best_distance,
        )
    if max_distance is not None and best_distance is not None and best_distance > max_distance:
        return EvidenceAssessment(
            sufficient=False,
            reason=f"best distance {best_distance:.4f} exceeds {max_distance:.4f}",
            result_count=len(chunks),
            best_distance=best_distance,
        )
    return EvidenceAssessment(
        sufficient=True,
        reason="minimum evidence rules satisfied",
        result_count=len(chunks),
        best_distance=best_distance,
    )


def _build_document_filter(document_ids: Sequence[str] | None) -> dict[str, Any] | None:
    unique_ids = list(dict.fromkeys(document_ids or []))
    if not unique_ids:
        return None
    if len(unique_ids) == 1:
        return {"document_id": unique_ids[0]}
    return {"document_id": {"$in": unique_ids}}


def _chunk_from_document(document: Document, *, distance: float | None) -> RetrievedChunk:
    metadata: Mapping[str, Any] = document.metadata
    chunk_id = document.id or _required_str(metadata, "chunk_id")
    return RetrievedChunk(
        chunk_id=chunk_id,
        content=document.page_content,
        document_id=_required_str(metadata, "document_id"),
        file_name=_required_str(metadata, "file_name"),
        chunk_index=_required_int(metadata, "chunk_index"),
        content_sha256=_required_str(metadata, "content_sha256"),
        distance=distance,
        page=_optional_int(metadata, "page"),
        section=_optional_str(metadata, "section"),
        paragraph=_optional_int(metadata, "paragraph"),
    )


def _deduplicate_chunks(
    chunks: Sequence[RetrievedChunk],
    *,
    threshold: float,
) -> list[RetrievedChunk]:
    kept: list[RetrievedChunk] = []
    normalized_kept: list[str] = []
    for chunk in chunks:
        normalized = " ".join(chunk.content.lower().split())
        if not normalized:
            continue
        if any(
            normalized == existing
            or SequenceMatcher(None, normalized, existing).ratio() >= threshold
            for existing in normalized_kept
        ):
            continue
        kept.append(chunk)
        normalized_kept.append(normalized)
    return kept


def _required_str(metadata: Mapping[str, Any], key: str) -> str:
    value = metadata.get(key)
    if not isinstance(value, str) or not value:
        raise RetrievalError(f"stored chunk metadata is missing {key!r}")
    return value


def _required_int(metadata: Mapping[str, Any], key: str) -> int:
    value = metadata.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise RetrievalError(f"stored chunk metadata is missing {key!r}")
    return value


def _optional_str(metadata: Mapping[str, Any], key: str) -> str | None:
    value = metadata.get(key)
    return value if isinstance(value, str) else None


def _optional_int(metadata: Mapping[str, Any], key: str) -> int | None:
    value = metadata.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None
