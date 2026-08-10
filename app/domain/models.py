"""Storage-facing domain records."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""

    return datetime.now(UTC)


class DocumentStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class DocumentRecord:
    id: str
    name: str
    media_type: str
    size_bytes: int
    sha256: str
    storage_path: str
    status: DocumentStatus
    chunk_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ConversationRecord:
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class MessageRecord:
    id: str
    conversation_id: str
    role: MessageRole
    content: str
    citations: list[dict[str, Any]] | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class FeedbackRecord:
    id: str
    message_id: str
    score: int
    comment: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class StoredFile:
    relative_path: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class ValidatedUpload:
    file_name: str
    media_type: str
    content: bytes
    sha256: str


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: str
    content: str
    document_id: str
    file_name: str
    chunk_index: int
    content_sha256: str
    distance: float | None
    page: int | None = None
    section: str | None = None
    paragraph: int | None = None


@dataclass(frozen=True, slots=True)
class EvidenceAssessment:
    sufficient: bool
    reason: str
    result_count: int
    best_distance: float | None


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    query: str
    chunks: tuple[RetrievedChunk, ...]
    assessment: EvidenceAssessment


@dataclass(frozen=True, slots=True)
class SourceReference:
    source_id: str
    chunk: RetrievedChunk


@dataclass(frozen=True, slots=True)
class EvidenceBank:
    sources: tuple[SourceReference, ...]


@dataclass(frozen=True, slots=True)
class AnswerDraft:
    answer: str
    citation_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Citation:
    number: int
    source_id: str
    chunk_id: str
    document_id: str
    file_name: str
    excerpt: str
    page: int | None = None
    section: str | None = None
    paragraph: int | None = None


@dataclass(frozen=True, slots=True)
class CitationValidationResult:
    answer: str
    citations: tuple[Citation, ...]
