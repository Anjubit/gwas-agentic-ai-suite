"""Typed failures for the evidence boundary."""


class EvidenceError(RuntimeError):
    """Base evidence-boundary error."""


class EvidenceGateError(EvidenceError):
    """A governing upstream state is ineligible."""


class EvidenceInputError(EvidenceError):
    """An input artifact, target, policy, or reference is invalid."""


class EvidenceExecutionError(EvidenceError):
    """The authoritative retrieval implementation failed."""


class EvidenceArtifactError(EvidenceError):
    """A retrieval or integration artifact is malformed or inconsistent."""
