"""PDF, Markdown, and text loader tests."""

import pytest

from app.core.errors import DocumentParsingError
from app.domain.models import ValidatedUpload
from app.infrastructure.loaders import load_documents
from app.services.document_validation import validate_upload
from tests.pdf_factory import text_pdf


def test_markdown_loader_preserves_heading_path() -> None:
    upload = _validated_text(
        "notes.md",
        "# Main\n\nIntroduction.\n\n## Child\n\nChild content.",
        "text/markdown",
    )

    documents = load_documents(upload, max_pdf_pages=10)

    assert [document.metadata.get("section") for document in documents] == [
        "Main",
        "Main / Child",
    ]
    assert "Introduction" in documents[0].page_content
    assert "Child content" in documents[1].page_content


def test_text_loader_preserves_paragraph_numbers() -> None:
    upload = _validated_text("notes.txt", "First paragraph.\n\nSecond paragraph.", "text/plain")

    documents = load_documents(upload, max_pdf_pages=10)

    assert [document.metadata["paragraph"] for document in documents] == [1, 2]


def test_pdf_loader_preserves_one_based_page_number() -> None:
    content = text_pdf("Traceable PDF content")
    upload = validate_upload(
        original_name="guide.pdf",
        declared_media_type="application/pdf",
        content=content,
        max_size_bytes=100_000,
    )

    documents = load_documents(upload, max_pdf_pages=10)

    assert len(documents) == 1
    assert documents[0].metadata["page"] == 1
    assert "Traceable PDF content" in documents[0].page_content


def test_pdf_page_limit_is_enforced() -> None:
    content = text_pdf("Page content")
    upload = ValidatedUpload(
        file_name="guide.pdf",
        media_type="application/pdf",
        content=content,
        sha256="a" * 64,
    )

    with pytest.raises(DocumentParsingError, match="page limit"):
        load_documents(upload, max_pdf_pages=0)


def _validated_text(file_name: str, text: str, media_type: str) -> ValidatedUpload:
    return validate_upload(
        original_name=file_name,
        declared_media_type=media_type,
        content=text.encode(),
        max_size_bytes=10_000,
    )
