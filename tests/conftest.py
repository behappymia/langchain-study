"""Shared pytest fixtures."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings.model_validate(
        {
            "app_env": "test",
            "app_data_dir": tmp_path,
            "app_database_path": tmp_path / "app.db",
            "app_checkpoint_database_path": tmp_path / "checkpoints.db",
            "chroma_persist_directory": tmp_path / "chroma",
        }
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(test_settings)) as test_client:
        yield test_client
