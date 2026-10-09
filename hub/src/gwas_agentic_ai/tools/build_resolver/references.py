"""Paired GRCh37/GRCh38 build-reference registry (DL-001: labels are confirmed by coordinates)."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.enums import GenomeBuild

from .errors import BuildReferenceRegistryError
from .interface import BuildReferenceInputV1

REGISTRY_ENV = "GWAS_BUILD_REFERENCE_REGISTRY"
ROOT_ENV = "GWAS_BUILD_REFERENCE_ROOT"
_REPOSITORY_REGISTRY = Path(__file__).resolve().parents[4] / "configs" / "build_references.yaml"


def _reference(
    registry: dict, root: Path, build: GenomeBuild, *, verify_checksum: bool, use_index: bool
) -> BuildReferenceInputV1:
    try:
        entry = registry["references"][build.value]
        table_path = root / entry["filename"]
        table_sha256 = entry["sha256"]
    except (KeyError, TypeError) as exc:
        raise BuildReferenceRegistryError(f"registry has no complete {build.value} entry") from exc
    index = entry.get("index") if use_index else None
    metadata: dict[str, object] = {}
    if index:
        # Registered one-off position index (gwas-build-agent >= 1.3.0): indexed lookups
        # instead of streaming the table; provenance keeps the source-table checksum.
        path, sha256, size, role = root / index["filename"], index["sha256"], index.get("size_bytes"), "build_position_index"
        if index.get("source_sha256") != table_sha256:
            raise BuildReferenceRegistryError(f"{build.value} index is not registered against its source table")
        if not path.is_file():
            raise BuildReferenceRegistryError(
                f"{build.value} position index is missing: {path}; build it with "
                f"`gwas-build-agent build-position-index {table_path} {path}` or pass use_index=False"
            )
        metadata = {"index_of": entry["filename"], "source_table_sha256": table_sha256}
    else:
        path, sha256, size, role = table_path, table_sha256, entry.get("size_bytes"), "build_coordinate_reference"
        if not path.is_file():
            raise BuildReferenceRegistryError(f"{build.value} build reference is missing: {path}")
    registry_id = str(registry.get("registry_id", "unnamed"))
    return BuildReferenceInputV1(
        genome_build=build,
        path=path,
        identity=ReferenceIdentityV1(
            reference_id=f"{registry_id}:{build.value}",
            name=str(entry.get("name", path.name)),
            version=str(entry.get("version", "unversioned")),
            genome_build=build.value,
            source_uri=entry.get("source_uri"),
            artifacts=[
                ArtifactRefV1(
                    artifact_id=f"{registry_id}:{build.value}:file",
                    role=role,
                    uri=path.resolve().as_uri(),
                    sha256=sha256,
                    size_bytes=size,
                )
            ],
            metadata={
                "registry_id": registry_id,
                "review_status": registry.get("review_status", "UNREVIEWED"),
                **metadata,
            },
        ),
        verify_checksum=verify_checksum,
    )


def load_build_references(
    registry_path: str | Path | None = None,
    *,
    root: str | Path | None = None,
    verify_checksum: bool = True,
    use_index: bool = True,
) -> tuple[BuildReferenceInputV1, BuildReferenceInputV1]:
    """Return the (GRCh37, GRCh38) references declared by the registry.

    The registry path defaults to $GWAS_BUILD_REFERENCE_REGISTRY, then the repository's
    configs/build_references.yaml. The directory holding the files defaults to
    $GWAS_BUILD_REFERENCE_ROOT, then the registry's default_root. A registered position index is
    used by default (``use_index=False`` selects the raw tables).
    """
    path = Path(registry_path or os.environ.get(REGISTRY_ENV) or _REPOSITORY_REGISTRY)
    try:
        registry = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise BuildReferenceRegistryError(f"cannot read build-reference registry {path}: {exc}") from exc
    if not isinstance(registry, dict) or registry.get("schema_version") != "build_reference_registry.v1":
        raise BuildReferenceRegistryError(f"{path} is not a build_reference_registry.v1 document")
    root_value = root or os.environ.get(ROOT_ENV) or registry.get("default_root")
    if not root_value:
        raise BuildReferenceRegistryError("no reference root: pass root, set GWAS_BUILD_REFERENCE_ROOT, or set default_root")
    base = Path(root_value).expanduser()
    return (
        _reference(registry, base, GenomeBuild.GRCH37, verify_checksum=verify_checksum, use_index=use_index),
        _reference(registry, base, GenomeBuild.GRCH38, verify_checksum=verify_checksum, use_index=use_index),
    )
