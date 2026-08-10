"""Configuration unit tests."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_normalize_api_prefix() -> None:
    settings = Settings.model_validate({"app_env": "test", "app_api_prefix": "/api/v1/"})

    assert settings.app_api_prefix == "/api/v1"
    assert settings.docs_enabled is True


def test_settings_hide_secrets_from_repr() -> None:
    settings = Settings.model_validate(
        {"model_api_key": "model-secret", "langsmith_api_key": "langsmith-secret"}
    )

    rendered = repr(settings)
    assert "model-secret" not in rendered
    assert "langsmith-secret" not in rendered


def test_settings_reject_invalid_port() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"app_port": 70000})


def test_settings_reject_prefix_without_leading_slash() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"app_api_prefix": "api/v1"})


def test_settings_reject_chunk_overlap_not_smaller_than_chunk_size() -> None:
    with pytest.raises(ValidationError, match="CHUNK_OVERLAP"):
        Settings.model_validate(
            {
                "ingestion_chunk_size": 100,
                "ingestion_chunk_overlap": 100,
            }
        )


@pytest.mark.parametrize(
    "values",
    [
        {"retrieval_fetch_k": 4, "retrieval_top_k": 5},
        {"retrieval_top_k": 2, "retrieval_min_results": 3},
    ],
)
def test_settings_reject_inconsistent_retrieval_limits(values: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate(values)
