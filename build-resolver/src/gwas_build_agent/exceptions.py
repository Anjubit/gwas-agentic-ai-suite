class GWASBuildAgentError(Exception):
    """Base error for the package."""


class InputFormatError(GWASBuildAgentError):
    """Raised when a summary-statistics file cannot be parsed safely."""


class ReferenceError(GWASBuildAgentError):
    """Raised when a reference resource is missing or invalid."""
