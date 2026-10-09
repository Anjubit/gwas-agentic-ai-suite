"""Read-only port and adapter for the authoritative deterministic build resolver."""

from .adapter import GenomeBuildResolverAdapter
from .errors import (
    BuildReferenceRegistryError,
    BuildResolverAdapterError,
    InputMutationError,
    ResolverInputError,
    ResolverMappingError,
    ResolverUnavailableError,
)
from .gating import BuildGateOutcome, BuildGateResultV1, evaluate_build_gate
from .interface import (
    BuildGatePolicyV1,
    BuildReferenceInputV1,
    BuildResolverOptionsV1,
    BuildResolverPort,
    BuildResolverRequestV1,
)
from .references import load_build_references

__all__ = [
    "BuildGateOutcome",
    "BuildGatePolicyV1",
    "BuildGateResultV1",
    "BuildReferenceInputV1",
    "BuildReferenceRegistryError",
    "BuildResolverAdapterError",
    "BuildResolverOptionsV1",
    "BuildResolverPort",
    "BuildResolverRequestV1",
    "GenomeBuildResolverAdapter",
    "InputMutationError",
    "ResolverInputError",
    "ResolverMappingError",
    "ResolverUnavailableError",
    "evaluate_build_gate",
    "load_build_references",
]
