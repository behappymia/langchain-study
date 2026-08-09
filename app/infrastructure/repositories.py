"""SQLite repositories for application metadata."""

import json
import sqlite3
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import uuid4

import aiosqlite

from app.core.errors import DuplicateDocumentError, RecordNotFoundError
from app.domain.models import (
    ConversationRecord,
    DocumentRecord,
    DocumentStatus,
    FeedbackRecord,
    MessageRecord,
    MessageRole,
    utc_now,
)
from app.infrastructure.database import Database


def _parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _document_from_row(row: aiosqlite.Row) -> DocumentRecord:
    return DocumentRecord(
        id=row["id"],
        name=row["name"],
        media_type=row["media_type"],
        size_bytes=row["size_bytes"],
        sha256=row["sha256"],
        storage_path=row["storage_path"],
        status=DocumentStatus(row["status"]),
        chunk_count=row["chunk_count"],
        error_message=row["error_message"],
        created_at=_parse_datetime(row["created_at"]),
        updated_at=_parse_datetime(row["updated_at"]),
    )


def _conversation_from_row(row: aiosqlite.Row) -> ConversationRecord:
    return ConversationRecord(
        id=row["id"],
        title=row["title"],
        created_at=_parse_datetime(row["created_at"]),
        updated_at=_parse_datetime(row["updated_at"]),
    )


def _message_from_row(row: aiosqlite.Row) -> MessageRecord:
    citations_raw = row["citations_json"]
    citations = json.loads(citations_raw) if citations_raw else None
    return MessageRecord(
        id=row["id"],
        conversation_id=row["conversation_id"],
        role=MessageRole(row["role"]),
        content=row["content"],
        citations=citations,
        created_at=_parse_datetime(row["created_at"]),
    )


def _feedback_from_row(row: aiosqlite.Row) -> FeedbackRecord:
    return FeedbackRecord(
        id=row["id"],
        message_id=row["message_id"],
        score=row["score"],
        comment=row["comment"],
        created_at=_parse_datetime(row["created_at"]),
    )


class DocumentsRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self,
        *,
        name: str,
        media_type: str,
        size_bytes: int,
        sha256: str,
        storage_path: str,
        document_id: str | None = None,
    ) -> DocumentRecord:
        record_id = document_id or str(uuid4())
        now = utc_now().isoformat()
        try:
            await self.database.connection.execute(
                """
                INSERT INTO documents(
                    id, name, media_type, size_bytes, sha256, storage_path,
                    status, chunk_count, error_message, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?)
                """,
                (
                    record_id,
                    name,
                    media_type,
                    size_bytes,
                    sha256,
                    storage_path,
                    DocumentStatus.PENDING.value,
                    now,
                    now,
                ),
            )
            await self.database.connection.commit()
        except sqlite3.IntegrityError as exc:
            existing = await self.get_by_hash(sha256)
            if existing is not None:
                raise DuplicateDocumentError(sha256, existing.id) from exc
            raise
        return await self.require(record_id)

    async def get(self, document_id: str) -> DocumentRecord | None:
        row = await _fetch_one(
            self.database.connection,
            "SELECT * FROM documents WHERE id = ?",
            (document_id,),
        )
        return _document_from_row(row) if row else None

    async def require(self, document_id: str) -> DocumentRecord:
        record = await self.get(document_id)
        if record is None:
            raise RecordNotFoundError(f"document not found: {document_id}")
        return record

    async def get_by_hash(self, sha256: str) -> DocumentRecord | None:
        row = await _fetch_one(
            self.database.connection,
            "SELECT * FROM documents WHERE sha256 = ?",
            (sha256,),
        )
        return _document_from_row(row) if row else None

    async def list(self) -> list[DocumentRecord]:
        rows = await _fetch_all(
            self.database.connection,
            "SELECT * FROM documents ORDER BY created_at DESC",
        )
        return [_document_from_row(row) for row in rows]

    async def update_status(
        self,
        document_id: str,
        status: DocumentStatus,
        *,
        chunk_count: int = 0,
        error_message: str | None = None,
    ) -> DocumentRecord:
        cursor = await self.database.connection.execute(
            """
            UPDATE documents
            SET status = ?, chunk_count = ?, error_message = ?, updated_at = ?
            WHERE id = ?
            """,
            (status.value, chunk_count, error_message, utc_now().isoformat(), document_id),
        )
        await self.database.connection.commit()
        if cursor.rowcount == 0:
            raise RecordNotFoundError(f"document not found: {document_id}")
        return await self.require(document_id)

    async def delete(self, document_id: str) -> bool:
        cursor = await self.database.connection.execute(
            "DELETE FROM documents WHERE id = ?",
            (document_id,),
        )
        await self.database.connection.commit()
        return cursor.rowcount > 0


class ConversationsRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(self, title: str, conversation_id: str | None = None) -> ConversationRecord:
        record_id = conversation_id or str(uuid4())
        now = utc_now().isoformat()
        await self.database.connection.execute(
            "INSERT INTO conversations(id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (record_id, title, now, now),
        )
        await self.database.connection.commit()
        return await self.require(record_id)

    async def get(self, conversation_id: str) -> ConversationRecord | None:
        row = await _fetch_one(
            self.database.connection,
            "SELECT * FROM conversations WHERE id = ?",
            (conversation_id,),
        )
        return _conversation_from_row(row) if row else None

    async def require(self, conversation_id: str) -> ConversationRecord:
        record = await self.get(conversation_id)
        if record is None:
            raise RecordNotFoundError(f"conversation not found: {conversation_id}")
        return record

    async def list(self) -> list[ConversationRecord]:
        rows = await _fetch_all(
            self.database.connection,
            "SELECT * FROM conversations ORDER BY updated_at DESC",
        )
        return [_conversation_from_row(row) for row in rows]

    async def delete(self, conversation_id: str) -> bool:
        cursor = await self.database.connection.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conversation_id,),
        )
        await self.database.connection.commit()
        return cursor.rowcount > 0


class MessagesRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self,
        *,
        conversation_id: str,
        role: MessageRole,
        content: str,
        citations: list[dict[str, Any]] | None = None,
        message_id: str | None = None,
    ) -> MessageRecord:
        record_id = message_id or str(uuid4())
        now = utc_now().isoformat()
        citations_json = (
            json.dumps(citations, ensure_ascii=False) if citations is not None else None
        )
        await self.database.connection.execute(
            """
            INSERT INTO messages(id, conversation_id, role, content, citations_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (record_id, conversation_id, role.value, content, citations_json, now),
        )
        await self.database.connection.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id),
        )
        await self.database.connection.commit()
        return await self.require(record_id)

    async def require(self, message_id: str) -> MessageRecord:
        row = await _fetch_one(
            self.database.connection,
            "SELECT * FROM messages WHERE id = ?",
            (message_id,),
        )
        if row is None:
            raise RecordNotFoundError(f"message not found: {message_id}")
        return _message_from_row(row)

    async def list_for_conversation(self, conversation_id: str) -> list[MessageRecord]:
        rows = await _fetch_all(
            self.database.connection,
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
            (conversation_id,),
        )
        return [_message_from_row(row) for row in rows]


class FeedbackRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self,
        *,
        message_id: str,
        score: int,
        comment: str | None = None,
        feedback_id: str | None = None,
    ) -> FeedbackRecord:
        if score not in {-1, 1}:
            raise ValueError("feedback score must be -1 or 1")
        record_id = feedback_id or str(uuid4())
        await self.database.connection.execute(
            """
            INSERT INTO feedback(id, message_id, score, comment, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (record_id, message_id, score, comment, utc_now().isoformat()),
        )
        await self.database.connection.commit()
        return await self.require(record_id)

    async def require(self, feedback_id: str) -> FeedbackRecord:
        row = await _fetch_one(
            self.database.connection,
            "SELECT * FROM feedback WHERE id = ?",
            (feedback_id,),
        )
        if row is None:
            raise RecordNotFoundError(f"feedback not found: {feedback_id}")
        return _feedback_from_row(row)


async def _fetch_one(
    connection: aiosqlite.Connection,
    query: str,
    parameters: Sequence[Any] = (),
) -> aiosqlite.Row | None:
    cursor = await connection.execute(query, parameters)
    row = await cursor.fetchone()
    await cursor.close()
    return row


async def _fetch_all(
    connection: aiosqlite.Connection,
    query: str,
    parameters: Sequence[Any] = (),
) -> list[aiosqlite.Row]:
    cursor = await connection.execute(query, parameters)
    rows = await cursor.fetchall()
    await cursor.close()
    return list(rows)
