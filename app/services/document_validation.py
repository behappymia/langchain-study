"""Validation and normalization for untrusted uploaded documents."""

import hashlib
from pathlib import PurePosixPath

from app.core.errors import DocumentValidationError
from app.domain.models import ValidatedUpload

_SUPPORTED_MEDIA_TYPES: dict[str, tuple[str, frozenset[str]]] = {
    ".pdf": ("application/pdf", frozenset({"application/pdf"})),
    ".md": (
        "text/markdown",
        frozenset({"text/markdown", "text/plain", "application/octet-stream"}),
    ),
    ".markdown": (
        "text/markdown",
        frozenset({"text/markdown", "text/plain", "application/octet-stream"}),
    ),
    ".txt": ("text/plain", frozenset({"text/plain", "application/octet-stream"})),
}


def validate_upload(
    *,
    original_name: str,
    declared_media_type: str | None,
    content: bytes,
    max_size_bytes: int,
) -> ValidatedUpload:
    """Return canonical upload data or reject it before any persistence."""

    file_name = _normalize_file_name(original_name)
    suffix = PurePosixPath(file_name).suffix.lower()
    media_config = _SUPPORTED_MEDIA_TYPES.get(suffix)
    if media_config is None:
        raise DocumentValidationError(f"unsupported document extension: {suffix or '<none>'}")

    if not content:
        raise DocumentValidationError("uploaded document is empty")
    if len(content) > max_size_bytes:
        raise DocumentValidationError(
            f"uploaded document exceeds the {max_size_bytes}-byte size limit"
        )

    canonical_media_type, allowed_media_types = media_config
    normalized_declared_type = (declared_media_type or "").split(";", 1)[0].strip().lower()
    if normalized_declared_type and normalized_declared_type not in allowed_media_types:
        raise DocumentValidationError(
            f"media type {normalized_declared_type!r} does not match extension {suffix!r}"
        )

    if suffix == ".pdf":
        if not content[:1024].lstrip().startswith(b"%PDF-"):
            raise DocumentValidationError("PDF signature is missing")
    else:
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentValidationError("text documents must use UTF-8 encoding") from exc

    return ValidatedUpload(
        file_name=file_name,
        media_type=canonical_media_type,
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
    )


def _normalize_file_name(original_name: str) -> str:
    normalized = original_name.strip().replace("\\", "/")
    file_name = PurePosixPath(normalized).name
    if not file_name or file_name in {".", ".."} or "\x00" in file_name:
        raise DocumentValidationError("document file name is invalid")
    if len(file_name) > 255:
        raise DocumentValidationError("document file name is too long")
    return file_name
