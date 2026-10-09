"""Fail-closed harmonisation adapter errors."""


class HarmonisationAdapterError(RuntimeError):
    """Base error for the governed harmonisation boundary."""


class HarmonisationGateError(HarmonisationAdapterError):
    """The build contract does not authorize harmonisation."""


class HarmonisationInputError(HarmonisationAdapterError):
    """An input, configuration, or reference failed validation."""


class HarmonisationExecutionError(HarmonisationAdapterError):
    """The deterministic harmoniser failed."""


class HarmonisationArtifactError(HarmonisationAdapterError):
    """A required output artifact is missing or invalid."""


class HarmonisationEscalationError(HarmonisationAdapterError):
    """The harmoniser stopped because input values contradict declared semantics; human review is required."""

    def __init__(self, message: str, escalation: dict) -> None:
        super().__init__(message)
        self.escalation = escalation
