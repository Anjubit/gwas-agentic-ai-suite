"""Bounded Phase 3 Supervisor: the AI proposes workflow actions; deterministic tools decide science.

Exports are resolved lazily so that the deterministic guardrail module can import supervisor submodules
(router, errors) without importing the loop that depends on it.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

_EXPORTS = {
    "HarmonisationInputsV1": ".inputs",
    "PostGWASInputsV1": ".inputs",
    "SupervisorRunInputsV1": ".inputs",
    "load_policy": ".inputs",
    "Supervisor": ".loop",
    "SupervisorRunResult": ".loop",
    "SupervisorTools": ".executor",
    "select_evidence_targets": ".executor",
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    if name not in _EXPORTS:
        raise AttributeError(name)
    return getattr(import_module(_EXPORTS[name], __name__), name)
