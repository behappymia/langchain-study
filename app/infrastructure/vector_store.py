"""Chroma process resource and LangChain vector-store factory."""

from pathlib import Path

import anyio
import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from app.core.errors import StorageNotReadyError


class ChromaResource:
    """Own the local persistent Chroma client and collection."""

    def __init__(self, persist_directory: Path, collection_name: str) -> None:
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        self._client: ClientAPI | None = None
        self._collection: Collection | None = None

    @property
    def client(self) -> ClientAPI:
        if self._client is None:
            raise StorageNotReadyError("Chroma is not initialized")
        return self._client

    @property
    def collection(self) -> Collection:
        if self._collection is None:
            raise StorageNotReadyError("Chroma collection is not initialized")
        return self._collection

    async def initialize(self) -> None:
        self.persist_directory.mkdir(parents=True, exist_ok=True)

        def initialize_sync() -> tuple[ClientAPI, Collection]:
            client = chromadb.PersistentClient(path=str(self.persist_directory))
            collection = client.get_or_create_collection(name=self.collection_name)
            return client, collection

        self._client, self._collection = await anyio.to_thread.run_sync(initialize_sync)

    async def heartbeat(self) -> int:
        return await anyio.to_thread.run_sync(self.client.heartbeat)

    def as_langchain(self, embeddings: Embeddings) -> Chroma:
        """Create the LangChain integration over the owned collection."""

        return Chroma(
            client=self.client,
            collection_name=self.collection_name,
            embedding_function=embeddings,
        )

    async def delete_by_document_id(self, document_id: str) -> int:
        def delete_sync() -> int:
            result = self.collection.get(where={"document_id": document_id})
            ids = result.get("ids") or []
            if ids:
                self.collection.delete(ids=ids)
            return len(ids)

        return await anyio.to_thread.run_sync(delete_sync)

    async def close(self) -> None:
        # Chroma PersistentClient does not expose a public close method.
        self._collection = None
        self._client = None
