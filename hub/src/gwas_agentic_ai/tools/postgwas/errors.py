"""Fail-closed post-GWAS adapter errors."""


class PostGWASAdapterError(RuntimeError):
    """Base error for the governed integration boundary."""


class PostGWASGateError(PostGWASAdapterError):
    """An upstream scientific approval or build gate was not satisfied."""


class PostGWASInputError(PostGWASAdapterError):
    """An input, identifier, configuration, or reference is invalid."""


class PostGWASExecutionError(PostGWASAdapterError):
    """The authoritative deterministic package failed."""


class PostGWASArtifactError(PostGWASAdapterError):
    """A written output or checksum did not satisfy the boundary."""
