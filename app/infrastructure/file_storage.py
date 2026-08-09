"""Controlled local storage for uploaded source files."""

import hashlib
import os
import re
from pathlib import Path
from uuid import uuid4

import anyio

from app.core.errors import StorageError
from app.domain.models import StoredFile

_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_SAFE_SUFFIX = re.compile(r"^\.[A-Za-z0-9]{1,12}$")


class FileStorage:
    """Persist files under one configured root using server-generated names."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.uploads_dir = self.root / "uploads"

    async def initialize(self) -> None:
        await anyio.to_thread.run_sync(lambda: self.uploads_dir.mkdir(parents=True, exist_ok=True))

    async def save(self, document_id: str, original_name: str, content: bytes) -> StoredFile:
        return await anyio.to_thread.run_sync(
            self._save_sync,
            document_id,
            original_name,
            content,
        )

    async def read(self, relative_path: str) -> bytes:
        path = self.resolve(relative_path)
        return await anyio.to_thread.run_sync(path.read_bytes)

    async def delete(self, relative_path: str) -> bool:
        path = self.resolve(relative_path)

        def delete_if_present() -> bool:
            if not path.exists():
                return False
            path.unlink()
            return True

        return await anyio.to_thread.run_sync(delete_if_present)

    def resolve(self, relative_path: str) -> Path:
        candidate = (self.root / relative_path).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise StorageError("file path escapes the configured data directory")
        return candidate

    def _save_sync(self, document_id: str, original_name: str, content: bytes) -> StoredFile:
        if not _SAFE_IDENTIFIER.fullmatch(document_id):
            raise StorageError("document ID contains unsafe characters")

        suffix = Path(original_name).suffix.lower()
        if suffix and not _SAFE_SUFFIX.fullmatch(suffix):
            raise StorageError("file suffix contains unsafe characters")

        destination = self.resolve(f"uploads/{document_id}{suffix}")
        temporary = self.resolve(f"uploads/.{document_id}.{uuid4().hex}.tmp")
        digest = hashlib.sha256()

        try:
            with temporary.open("xb") as file_handle:
                file_handle.write(content)
                digest.update(content)
                file_handle.flush()
                os.fsync(file_handle.fileno())
            os.replace(temporary, destination)
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            raise StorageError(f"failed to persist uploaded file: {exc}") from exc

        return StoredFile(
            relative_path=destination.relative_to(self.root).as_posix(),
            sha256=digest.hexdigest(),
            size_bytes=len(content),
        )
