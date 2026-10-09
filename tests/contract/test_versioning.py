import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.base import ArtifactRefV1


def test_contract_rejects_wrong_schema_version():
    with pytest.raises(ValidationError):
        ArtifactRefV1(
            schema_version="artifact_ref.v2",
            artifact_id="artifact-1",
            role="input",
            uri="file:///controlled/input.tsv",
            sha256="a" * 64,
        )
