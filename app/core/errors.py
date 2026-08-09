"""Application exception hierarchy."""


class ApplicationError(Exception):
    """Base class for expected domain and infrastructure failures."""

    code = "APPLICATION_ERROR"


class ConfigurationError(ApplicationError):
    """Raised when runtime configuration cannot support an operation."""

    code = "CONFIGURATION_ERROR"
