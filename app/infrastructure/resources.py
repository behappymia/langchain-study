"""Application-level storage resource composition."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.file_storage import FileStorage
from app.infrastructure.repositories import (
    ConversationsRepository,
    DocumentsRepository,
    FeedbackRepository,
    MessagesRepository,
)
from app.infrastructure.vector_store import ChromaResource


@dataclass(frozen=True, slots=True)
class ApplicationResources:
    database: Database
    documents: DocumentsRepository
    conversations: ConversationsRepository
    messages: MessagesRepository
    feedback: FeedbackRepository
    files: FileStorage
    chroma: ChromaResource
    checkpointer: AsyncSqliteSaver


@asynccontextmanager
async def create_resources(settings: Settings) -> AsyncIterator[ApplicationResources]:
    """Initialize all local persistence resources and close them in reverse order."""

    database = Database(settings.app_database_path)
    files = FileStorage(settings.app_data_dir)
    chroma = ChromaResource(
        settings.chroma_persist_directory,
        settings.chroma_collection,
    )

    await database.connect()
    try:
        await database.initialize()
        await files.initialize()
        await chroma.initialize()
        settings.app_checkpoint_database_path.parent.mkdir(parents=True, exist_ok=True)

        async with AsyncSqliteSaver.from_conn_string(
            str(settings.app_checkpoint_database_path)
        ) as checkpointer:
            await checkpointer.setup()
            yield ApplicationResources(
                database=database,
                documents=DocumentsRepository(database),
                conversations=ConversationsRepository(database),
                messages=MessagesRepository(database),
                feedback=FeedbackRepository(database),
                files=files,
                chroma=chroma,
                checkpointer=checkpointer,
            )
    finally:
        await chroma.close()
        await database.close()
