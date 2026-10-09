from __future__ import annotations

import hashlib

import pytest
import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1
from gwas_agentic_ai.tools.harmonisation.errors import HarmonisationInputError
from gwas_agentic_ai.tools.harmonisation.validation import verify_reference_registry


def _bundle_and_identity(tmp_path):
    paths = {}
    for name in ("fasta", "fai", "dbsnp", "tbi", "chain"):
        path = tmp_path / name
        path.write_text(f"{name}\n", encoding="utf-8")
        paths[name] = path
    bundle = {
        "grch37": {
            "fasta": {"path": str(paths["fasta"]), "index_path": str(paths["fai"])},
            "dbsnp": {"path": str(paths["dbsnp"]), "index_path": str(paths["tbi"])},
        },
        "chains": {"grch37_to_grch38": {"path": str(paths["chain"])}},
    }
    bundle_path = tmp_path / "bundle.yaml"
    bundle_path.write_text(yaml.safe_dump(bundle), encoding="utf-8")
    artifacts = [
        ArtifactRefV1(
            artifact_id=f"ref:{name}",
            role=name,
            uri=path.resolve().as_uri(),
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            size_bytes=path.stat().st_size,
        )
        for name, path in paths.items()
    ]
    identity = ReferenceIdentityV1(
        reference_id="test-reference-registry",
        name="test reference registry",
        version="1",
        genome_build="GRCh37",
        artifacts=artifacts,
    )
    return bundle_path, identity


def test_checksum_mismatch_fails_closed(tmp_path):
    bundle, identity = _bundle_and_identity(tmp_path)
    corrupted = identity.model_copy(
        update={
            "artifacts": [
                identity.artifacts[0].model_copy(update={"sha256": "0" * 64}),
                *identity.artifacts[1:],
            ]
        }
    )

    with pytest.raises(HarmonisationInputError, match="checksum mismatch"):
        verify_reference_registry(bundle, [corrupted])


def test_missing_required_reference_fails_closed(tmp_path):
    bundle, identity = _bundle_and_identity(tmp_path)
    incomplete = identity.model_copy(update={"artifacts": identity.artifacts[:-1]})

    with pytest.raises(HarmonisationInputError, match="absent from the checksummed registry"):
        verify_reference_registry(bundle, [incomplete])
