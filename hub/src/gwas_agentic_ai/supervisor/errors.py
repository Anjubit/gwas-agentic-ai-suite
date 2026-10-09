"""Typed Supervisor failures; none of them is ever coerced into a default."""


class SupervisorError(RuntimeError):
    """Base error for the Supervisor control plane."""


class SupervisorStateError(SupervisorError):
    """A state transition would violate a Supervisor invariant."""


class SupervisorIntegrityError(SupervisorError):
    """An artifact, state snapshot, or decision log failed identity verification."""


class ReviewDecisionError(SupervisorError):
    """A human-review decision does not match the paused review."""


class PromptTemplateError(SupervisorError):
    """The versioned prompt template is missing or malformed."""
