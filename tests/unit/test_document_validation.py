"""Untrusted document validation tests."""

import pytest

from app.core.errors import DocumentValidationError
from app.services.document_validation import validate_upload


def test_normalizes_file_name_media_type_and_hash() -> None:
    upload = validate_upload(
        original_name="../Notes.MD",
        declared_media_type="text/plain; charset=utf-8",
        content=b"# Notes\n\nContent",
        max_size_bytes=1024,
    )

    assert upload.file_name == "Notes.MD"
    assert upload.media_type == "text/markdown"
    assert len(upload.sha256) == 64


@pytest.mark.parametrize(
    ("name", "media_type", "content", "message"),
    [
        ("notes.docx", "application/octet-stream", b"content", "unsupported"),
        ("notes.txt", "application/pdf", b"content", "does not match"),
        ("notes.txt", "text/plain", b"", "empty"),
        ("notes.txt", "text/plain", b"\xff", "UTF-8"),
        ("notes.pdf", "application/pdf", b"not a PDF", "signature"),
    ],
)
def test_rejects_invalid_uploads(
    name: str,
    media_type: str,
    content: bytes,
    message: str,
) -> None:
    with pytest.raises(DocumentValidationError, match=message):
        validate_upload(
            original_name=name,
            declared_media_type=media_type,
            content=content,
            max_size_bytes=1024,
        )


def test_rejects_file_over_size_limit() -> None:
    with pytest.raises(DocumentValidationError, match="size limit"):
        validate_upload(
            original_name="notes.txt",
            declared_media_type="text/plain",
            content=b"12345",
            max_size_bytes=4,
        )
