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
