"""Protocols for bounded decision makers; implementations arrive after migration gates."""

from __future__ import annotations

from typing import Protocol

from gwas_agentic_ai.contracts.agent import AgentActionV1, AgentObservationV1


class BoundedDecisionAgent(Protocol):
    def choose_action(self, observations: list[AgentObservationV1]) -> AgentActionV1:
        """Choose exactly one action from the configured allowlist."""
