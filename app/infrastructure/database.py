"""Async SQLite connection and schema lifecycle."""

from pathlib import Path

import aiosqlite

from app.core.errors import StorageNotReadyError
from app.domain.models import utc_now
from app.infrastructure.schema import SCHEMA_SQL, SCHEMA_VERSION


class Database:
    """Own one asynchronous SQLite connection for the application process."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._connection: aiosqlite.Connection | None = None

    @property
    def connection(self) -> aiosqlite.Connection:
        if self._connection is None:
            raise StorageNotReadyError("database is not connected")
        return self._connection

    @property
    def is_connected(self) -> bool:
        return self._connection is not None

    async def connect(self) -> None:
        if self._connection is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = await aiosqlite.connect(self.path)
        connection.row_factory = aiosqlite.Row
        await connection.execute("PRAGMA foreign_keys = ON")
        await connection.execute("PRAGMA journal_mode = WAL")
        await connection.execute("PRAGMA busy_timeout = 5000")
        self._connection = connection

    async def initialize(self) -> None:
        connection = self.connection
        await connection.executescript(SCHEMA_SQL)
        await connection.execute(
            "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
            (SCHEMA_VERSION, utc_now().isoformat()),
        )
        await connection.commit()

    async def ping(self) -> bool:
        cursor = await self.connection.execute("SELECT 1")
        row = await cursor.fetchone()
        await cursor.close()
        return row is not None and row[0] == 1

    async def close(self) -> None:
        if self._connection is None:
            return
        await self._connection.close()
        self._connection = None
