"""Governed literature-evidence integration boundary."""

from .adapter import AuthoritativeEvidenceAdapter
from .errors import (
    EvidenceArtifactError,
    EvidenceExecutionError,
    EvidenceGateError,
    EvidenceInputError,
)
from .interface import EvidenceExecutionV1, EvidencePort

__all__ = [
    "AuthoritativeEvidenceAdapter",
    "EvidenceArtifactError",
    "EvidenceExecutionError",
    "EvidenceGateError",
    "EvidenceInputError",
    "EvidenceExecutionV1",
    "EvidencePort",
]
