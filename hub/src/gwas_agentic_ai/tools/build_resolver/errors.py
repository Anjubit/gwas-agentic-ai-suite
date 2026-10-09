"""Fail-closed errors raised at the build-resolver integration boundary."""


class BuildResolverAdapterError(RuntimeError):
    """Base error for adapter failures that cannot safely produce a contract."""


class ResolverUnavailableError(BuildResolverAdapterError):
    """The authoritative resolver package cannot be imported."""


class ResolverInputError(BuildResolverAdapterError):
    """An input or reference cannot be represented safely."""


class ResolverMappingError(BuildResolverAdapterError):
    """The resolver returned an unexpected or internally inconsistent state."""


class InputMutationError(BuildResolverAdapterError):
    """An input changed while the read-only resolver call was running."""


class BuildReferenceRegistryError(BuildResolverAdapterError):
    """The paired build-reference registry is missing, malformed, or points at absent files."""
