"""Application exception hierarchy."""


class ApplicationError(Exception):
    """Base class for expected domain and infrastructure failures."""

    code = "APPLICATION_ERROR"


class ConfigurationError(ApplicationError):
    """Raised when runtime configuration cannot support an operation."""

    code = "CONFIGURATION_ERROR"


class StorageError(ApplicationError):
    """Base class for local persistence failures."""

    code = "STORAGE_ERROR"


class StorageNotReadyError(StorageError):
    """Raised when a storage adapter is used before initialization."""

    code = "STORAGE_NOT_READY"


class DuplicateDocumentError(StorageError):
    """Raised when a document with the same content hash already exists."""

    code = "DUPLICATE_DOCUMENT"

    def __init__(self, sha256: str, existing_document_id: str | None = None) -> None:
        self.sha256 = sha256
        self.existing_document_id = existing_document_id
        super().__init__(f"document content already exists: {sha256}")


class RecordNotFoundError(StorageError):
    """Raised when a requested persisted record does not exist."""

    code = "RECORD_NOT_FOUND"


class DocumentValidationError(ApplicationError):
    """Raised when an uploaded document violates ingestion rules."""

    code = "DOCUMENT_VALIDATION_ERROR"


class DocumentParsingError(ApplicationError):
    """Raised when a supported document cannot produce usable text."""

    code = "DOCUMENT_PARSING_ERROR"


class DocumentIngestionError(ApplicationError):
    """Raised after an indexing failure has been rolled back."""

    code = "DOCUMENT_INGESTION_ERROR"

    def __init__(self, document_id: str, reason: str) -> None:
        self.document_id = document_id
        self.reason = reason
        super().__init__(f"document ingestion failed for {document_id}: {reason}")


class RetrievalError(ApplicationError):
    """Raised when a retrieval request or stored chunk is invalid."""

    code = "RETRIEVAL_ERROR"


class CitationValidationError(ApplicationError):
    """Raised when an answer cites sources outside its evidence bank."""

    code = "CITATION_VALIDATION_ERROR"
