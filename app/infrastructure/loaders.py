"""Type-specific document parsing with normalized source metadata."""

import re
from io import BytesIO

from langchain_core.documents import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.errors import DocumentParsingError
from app.domain.models import ValidatedUpload

_MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def load_documents(upload: ValidatedUpload, *, max_pdf_pages: int) -> list[Document]:
    """Parse one validated upload into source-level LangChain documents."""

    suffix = upload.file_name.lower().rsplit(".", 1)[-1]
    if suffix == "pdf":
        documents = _load_pdf(upload.content, max_pdf_pages=max_pdf_pages)
    elif suffix in {"md", "markdown"}:
        documents = _load_markdown(upload.content.decode("utf-8-sig"))
    elif suffix == "txt":
        documents = _load_text(upload.content.decode("utf-8-sig"))
    else:  # Validation owns the supported-extension policy.
        raise DocumentParsingError(f"no loader for document: {upload.file_name}")

    if not documents:
        raise DocumentParsingError("document contains no extractable text")
    return documents


def _load_pdf(content: bytes, *, max_pdf_pages: int) -> list[Document]:
    try:
        reader = PdfReader(BytesIO(content), strict=False)
    except (PdfReadError, OSError, ValueError) as exc:
        raise DocumentParsingError("PDF could not be parsed") from exc

    if reader.is_encrypted:
        raise DocumentParsingError("encrypted PDF files are not supported")
    if len(reader.pages) > max_pdf_pages:
        raise DocumentParsingError(f"PDF exceeds the {max_pdf_pages}-page limit")

    documents: list[Document] = []
    for page_number, page in enumerate(reader.pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception as exc:
            raise DocumentParsingError(f"PDF page {page_number} could not be extracted") from exc
        if text:
            documents.append(
                Document(
                    page_content=text,
                    metadata={
                        "locator_type": "page",
                        "page": page_number,
                        "source_index": page_number - 1,
                    },
                )
            )
    return documents


def _load_markdown(text: str) -> list[Document]:
    heading_stack: list[tuple[int, str]] = []
    current_lines: list[str] = []
    documents: list[Document] = []

    def flush_section() -> None:
        section_text = "\n".join(current_lines).strip()
        if not section_text:
            return
        metadata: dict[str, str | int] = {
            "locator_type": "section",
            "source_index": len(documents),
        }
        if heading_stack:
            metadata["section"] = " / ".join(title for _, title in heading_stack)
        documents.append(Document(page_content=section_text, metadata=metadata))

    for line in text.splitlines():
        match = _MARKDOWN_HEADING.match(line)
        if match is None:
            current_lines.append(line)
            continue

        flush_section()
        current_lines.clear()
        level = len(match.group(1))
        title = match.group(2).strip()
        while heading_stack and heading_stack[-1][0] >= level:
            heading_stack.pop()
        heading_stack.append((level, title))
        current_lines.append(line)

    flush_section()
    return documents


def _load_text(text: str) -> list[Document]:
    paragraphs = [
        paragraph.strip() for paragraph in re.split(r"\n\s*\n", text) if paragraph.strip()
    ]
    return [
        Document(
            page_content=paragraph,
            metadata={
                "locator_type": "paragraph",
                "paragraph": index,
                "source_index": index - 1,
            },
        )
        for index, paragraph in enumerate(paragraphs, start=1)
    ]
