"""Controlled local file storage tests."""

import hashlib
from pathlib import Path

import pytest

from app.core.errors import StorageError
from app.infrastructure.file_storage import FileStorage


@pytest.mark.asyncio
async def test_save_read_and_delete_file(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path)
    await storage.initialize()
    content = b"LangGraph persistence"

    stored = await storage.save("doc-1", "notes.TXT", content)

    assert stored.relative_path == "uploads/doc-1.txt"
    assert stored.sha256 == hashlib.sha256(content).hexdigest()
    assert stored.size_bytes == len(content)
    assert await storage.read(stored.relative_path) == content
    assert await storage.delete(stored.relative_path) is True
    assert await storage.delete(stored.relative_path) is False


@pytest.mark.asyncio
async def test_rejects_path_traversal(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path)
    await storage.initialize()

    with pytest.raises(StorageError, match="escapes"):
        storage.resolve("../outside.txt")

    with pytest.raises(StorageError, match="unsafe characters"):
        await storage.save("../doc", "notes.txt", b"content")
