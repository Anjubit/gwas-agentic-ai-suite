"""Default paired build references (DL-001: labels reach ALLOW only via coordinate validation)."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.contracts.build import BuildConfidence
from gwas_agentic_ai.contracts.enums import GenomeBuild
from gwas_agentic_ai.tools.build_resolver import (
    BuildGateOutcome,
    BuildGatePolicyV1,
    BuildReferenceRegistryError,
    BuildResolverRequestV1,
    GenomeBuildResolverAdapter,
    evaluate_build_gate,
    load_build_references,
)

HOWARD_SHA256 = "ae0e96fa7fc0791b59e1f2dc46463ab56702b793ec11ff74f572d3ee6d386ad2"


def _registry(tmp_path: Path, *, sha37: str, sha38: str, size: int) -> Path:
    registry = tmp_path / "build_references.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "schema_version": "build_reference_registry.v1",
                "registry_id": "test-registry",
                "review_status": "CONTRACT_TEST_ONLY",
                "default_root": str(tmp_path),
                "references": {
                    "GRCh37": {"filename": "r37.tsv", "name": "t", "version": "1", "sha256": sha37, "size_bytes": size},
                    "GRCh38": {"filename": "r38.tsv", "name": "t", "version": "1", "sha256": sha38, "size_bytes": size},
                },
            }
        ),
        encoding="utf-8",
    )
    return registry


def _write_refs(tmp_path: Path) -> tuple[str, str, int]:
    content37 = b"variant_id\tchromosome\tposition\nrs1\t1\t100\n"
    content38 = b"variant_id\tchromosome\tposition\nrs1\t1\t200\n"
    (tmp_path / "r37.tsv").write_bytes(content37)
    (tmp_path / "r38.tsv").write_bytes(content38)
    return hashlib.sha256(content37).hexdigest(), hashlib.sha256(content38).hexdigest(), len(content37)


def test_loader_returns_checksummed_paired_references(tmp_path, monkeypatch):
    # The registry's default_root is under test; an exported root would override it.
    monkeypatch.delenv("GWAS_BUILD_REFERENCE_ROOT", raising=False)
    sha37, sha38, size = _write_refs(tmp_path)
    grch37, grch38 = load_build_references(_registry(tmp_path, sha37=sha37, sha38=sha38, size=size))
    assert (grch37.genome_build, grch38.genome_build) == (GenomeBuild.GRCH37, GenomeBuild.GRCH38)
    assert grch37.path == tmp_path / "r37.tsv"
    assert grch37.verify_checksum is True
    assert grch37.identity.artifacts[0].sha256 == sha37
    assert grch38.identity.metadata["registry_id"] == "test-registry"


def test_loader_root_override(tmp_path):
    sha37, sha38, size = _write_refs(tmp_path)
    registry = _registry(tmp_path, sha37=sha37, sha38=sha38, size=size)
    moved = tmp_path / "moved"
    moved.mkdir()
    for name in ("r37.tsv", "r38.tsv"):
        (tmp_path / name).rename(moved / name)
    grch37, _ = load_build_references(registry, root=moved)
    assert grch37.path == moved / "r37.tsv"


def test_loader_fails_loudly_when_references_are_missing(tmp_path):
    registry = _registry(tmp_path, sha37="0" * 64, sha38="0" * 64, size=1)
    with pytest.raises(BuildReferenceRegistryError, match="r37.tsv"):
        load_build_references(registry)


def _registry_with_index(tmp_path: Path, sha37: str, sha38: str, size: int) -> Path:
    import hashlib as _hashlib

    for build in ("37", "38"):
        (tmp_path / f"r{build}.gbaidx").write_bytes(b"GBAIDX1\n-index-" + build.encode())
    registry = yaml.safe_load(_registry(tmp_path, sha37=sha37, sha38=sha38, size=size).read_text())
    for build, table_sha in (("GRCh37", sha37), ("GRCh38", sha38)):
        index = tmp_path / f"r{build[-2:]}.gbaidx"
        registry["references"][build]["index"] = {
            "filename": index.name,
            "sha256": _hashlib.sha256(index.read_bytes()).hexdigest(),
            "size_bytes": index.stat().st_size,
            "source_sha256": table_sha,
        }
    path = tmp_path / "build_references_indexed.yaml"
    path.write_text(yaml.safe_dump(registry), encoding="utf-8")
    return path


def test_loader_prefers_the_registered_position_index(tmp_path, monkeypatch):
    # The registry's default_root is under test; an exported root would override it.
    monkeypatch.delenv("GWAS_BUILD_REFERENCE_ROOT", raising=False)
    sha37, sha38, size = _write_refs(tmp_path)
    grch37, grch38 = load_build_references(_registry_with_index(tmp_path, sha37, sha38, size))
    assert grch37.path == tmp_path / "r37.gbaidx"
    assert grch37.verify_checksum is True
    assert grch37.identity.artifacts[0].role == "build_position_index"
    assert grch37.identity.metadata["source_table_sha256"] == sha37
    assert grch38.identity.metadata["index_of"] == "r38.tsv"


def test_loader_can_fall_back_to_the_source_table(tmp_path, monkeypatch):
    # The registry's default_root is under test; an exported root would override it.
    monkeypatch.delenv("GWAS_BUILD_REFERENCE_ROOT", raising=False)
    sha37, sha38, size = _write_refs(tmp_path)
    grch37, _ = load_build_references(_registry_with_index(tmp_path, sha37, sha38, size), use_index=False)
    assert grch37.path == tmp_path / "r37.tsv"


def test_registered_index_that_is_missing_fails_loudly(tmp_path):
    sha37, sha38, size = _write_refs(tmp_path)
    registry = _registry_with_index(tmp_path, sha37, sha38, size)
    (tmp_path / "r37.gbaidx").unlink()
    with pytest.raises(BuildReferenceRegistryError, match="build-position-index"):
        load_build_references(registry)


def test_repository_registry_indexes_point_at_their_source_tables():
    registry = Path(__file__).resolve().parents[3] / "configs" / "build_references.yaml"
    data = yaml.safe_load(registry.read_text(encoding="utf-8"))
    for entry in data["references"].values():
        assert entry["index"]["source_sha256"] == entry["sha256"]
        assert len(entry["index"]["sha256"]) == 64


def test_repository_registry_declares_both_builds():
    registry = Path(__file__).resolve().parents[3] / "configs" / "build_references.yaml"
    data = yaml.safe_load(registry.read_text(encoding="utf-8"))
    assert set(data["references"]) == {"GRCh37", "GRCh38"}
    for entry in data["references"].values():
        assert len(entry["sha256"]) == 64


@pytest.mark.scientific_external
def test_real_input_reaches_allow_through_coordinate_validation(resolver_root):
    """Smoke test, not a truth case: Howard 2019 test extract with the default registry."""
    howard = os.environ.get("GWAS_BUILD_HOWARD_INPUT")
    if not howard:
        pytest.skip("GWAS_BUILD_HOWARD_INPUT is not configured")
    try:
        grch37, grch38 = load_build_references()
    except BuildReferenceRegistryError as exc:
        pytest.skip(f"default build references unavailable: {exc}")
    summary = Path(howard)
    assert hashlib.sha256(summary.read_bytes()).hexdigest() == HOWARD_SHA256
    result = GenomeBuildResolverAdapter(implementation_root=resolver_root).resolve(
        BuildResolverRequestV1(
            run_id="smoke:howard",
            resolution_id="smoke:howard",
            summary_path=summary,
            grch37_reference=grch37,
            grch38_reference=grch38,
            gate_policy=BuildGatePolicyV1(
                policy_id="dl-001-high-only",
                proceed_confidences=frozenset({BuildConfidence.HIGH}),
            ),
        )
    )
    assert result.genome_build == GenomeBuild.GRCH37
    assert result.confidence == BuildConfidence.HIGH
    assert result.method == "coordinate_concordance"
    assert evaluate_build_gate(result).outcome == BuildGateOutcome.ALLOW_NEXT_STAGE
