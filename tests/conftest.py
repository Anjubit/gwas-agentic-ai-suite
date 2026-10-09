from datetime import UTC, datetime

import pytest

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1


@pytest.fixture
def now() -> datetime:
    return datetime.now(UTC)


@pytest.fixture
def artifact() -> ArtifactRefV1:
    return ArtifactRefV1(
        artifact_id="input-1",
        role="summary_statistics",
        uri="file:///controlled/input.tsv",
        sha256="a" * 64,
        size_bytes=42,
    )


@pytest.fixture
def provenance(now: datetime) -> ProvenanceLinkV1:
    return ProvenanceLinkV1(run_id="run-1", recorded_at=now)
