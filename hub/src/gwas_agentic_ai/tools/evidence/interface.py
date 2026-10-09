"""Stable port for deterministic/external literature retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from gwas_agentic_ai.contracts.base import ArtifactRefV1
from gwas_agentic_ai.contracts.evidence import EvidenceBundleV2, EvidenceRequestV1


@dataclass(frozen=True)
class EvidenceExecutionV1:
    bundle: EvidenceBundleV2
    bundle_artifact: ArtifactRefV1
    request_artifact: ArtifactRefV1
    integration_manifest_artifact: ArtifactRefV1
    raw_retrieval_artifacts: tuple[ArtifactRefV1, ...]


class EvidencePort(Protocol):
    def retrieve(self, request: EvidenceRequestV1, *, output_dir: Path) -> EvidenceExecutionV1:
        """Retrieve governed evidence without requiring an LLM."""
