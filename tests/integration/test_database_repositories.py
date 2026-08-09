"""SQLite schema and repository integration tests."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio

from app.core.errors import DuplicateDocumentError, RecordNotFoundError
from app.domain.models import DocumentStatus, MessageRole
from app.infrastructure.database import Database
from app.infrastructure.repositories import (
    ConversationsRepository,
    DocumentsRepository,
    FeedbackRepository,
    MessagesRepository,
)


@pytest_asyncio.fixture
async def database(tmp_path: Path) -> AsyncIterator[Database]:
    resource = Database(tmp_path / "app.db")
    await resource.connect()
    await resource.initialize()
    try:
        yield resource
    finally:
        await resource.close()


@pytest.mark.asyncio
async def test_database_initializes_schema_version(database: Database) -> None:
    cursor = await database.connection.execute("SELECT version FROM schema_migrations")
    row = await cursor.fetchone()
    await cursor.close()

    assert row is not None
    assert row["version"] == 1
    assert await database.ping() is True


@pytest.mark.asyncio
async def test_document_repository_lifecycle(database: Database) -> None:
    documents = DocumentsRepository(database)
    created = await documents.create(
        document_id="doc-1",
        name="guide.pdf",
        media_type="application/pdf",
        size_bytes=128,
        sha256="a" * 64,
        storage_path="uploads/doc-1.pdf",
    )

    assert created.status is DocumentStatus.PENDING
    assert await documents.get_by_hash("a" * 64) == created

    ready = await documents.update_status(
        created.id,
        DocumentStatus.READY,
        chunk_count=4,
    )
    assert ready.status is DocumentStatus.READY
    assert ready.chunk_count == 4
    assert await documents.list() == [ready]
    assert await documents.delete(created.id) is True
    assert await documents.get(created.id) is None

    with pytest.raises(RecordNotFoundError):
        await documents.require(created.id)


@pytest.mark.asyncio
async def test_document_hash_is_unique(database: Database) -> None:
    documents = DocumentsRepository(database)
    await documents.create(
        document_id="doc-1",
        name="first.txt",
        media_type="text/plain",
        size_bytes=4,
        sha256="b" * 64,
        storage_path="uploads/doc-1.txt",
    )

    with pytest.raises(DuplicateDocumentError) as error:
        await documents.create(
            document_id="doc-2",
            name="copy.txt",
            media_type="text/plain",
            size_bytes=4,
            sha256="b" * 64,
            storage_path="uploads/doc-2.txt",
        )

    assert error.value.existing_document_id == "doc-1"


@pytest.mark.asyncio
async def test_conversation_messages_feedback_and_cascade(database: Database) -> None:
    conversations = ConversationsRepository(database)
    messages = MessagesRepository(database)
    feedback = FeedbackRepository(database)

    conversation = await conversations.create("First conversation", "thread-1")
    user_message = await messages.create(
        message_id="message-1",
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content="What is checkpointing?",
    )
    assistant_message = await messages.create(
        message_id="message-2",
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content="It persists graph state.",
        citations=[{"document_id": "doc-1", "page": 2}],
    )
    created_feedback = await feedback.create(
        feedback_id="feedback-1",
        message_id=assistant_message.id,
        score=1,
        comment="Helpful",
    )

    stored_messages = await messages.list_for_conversation(conversation.id)
    assert [message.id for message in stored_messages] == [user_message.id, assistant_message.id]
    assert stored_messages[1].citations == [{"document_id": "doc-1", "page": 2}]
    assert created_feedback.score == 1

    assert await conversations.delete(conversation.id) is True
    with pytest.raises(RecordNotFoundError):
        await messages.require(user_message.id)
    with pytest.raises(RecordNotFoundError):
        await feedback.require(created_feedback.id)


@pytest.mark.asyncio
async def test_feedback_score_is_validated(database: Database) -> None:
    feedback = FeedbackRepository(database)

    with pytest.raises(ValueError, match="-1 or 1"):
        await feedback.create(message_id="message-1", score=0)
