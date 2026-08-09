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
