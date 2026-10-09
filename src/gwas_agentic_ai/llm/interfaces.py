"""Provider-neutral model interface; scientific code never depends on a model name."""

from __future__ import annotations

from typing import Protocol

from gwas_agentic_ai.contracts.agent import AgentActionV1, AgentObservationV1


class ActionModel(Protocol):
    def choose(
        self,
        *,
        observations: list[AgentObservationV1],
        allowed_actions: frozenset[str],
        prompt_version: str,
    ) -> AgentActionV1: ...
