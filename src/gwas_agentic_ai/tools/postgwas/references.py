"""Post-GWAS reference registry: checksummed LD-panel identities resolved under $GWAS_POSTGWAS_REFERENCE_ROOT."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1

from .errors import PostGWASInputError

ROOT_ENV = "GWAS_POSTGWAS_REFERENCE_ROOT"
REGISTRY_ENV = "GWAS_POSTGWAS_REFERENCE_REGISTRY"
_REPOSITORY_REGISTRY = Path(__file__).resolve().parents[4] / "configs" / "postgwas_references.yaml"
_LD_SUFFIXES = ("bed", "bim", "fam")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_registry(path: Path) -> dict[str, Any]:
    try:
        registry = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise PostGWASInputError(f"cannot read post-GWAS reference registry {path}: {exc}") from exc
    if not isinstance(registry, dict) or registry.get("schema_version") != "postgwas_reference_registry.v1":
        raise PostGWASInputError(f"{path} is not a postgwas_reference_registry.v1 document")
    return registry


def load_ld_panel(
    reference_key: str,
    *,
    registry_path: str | Path | None = None,
    root: str | Path | None = None,
    verify_checksum: bool = True,
) -> tuple[Path, ReferenceIdentityV1]:
    """Return (PLINK prefix, ReferenceIdentityV1) for a registered LD panel.

    The root is `root` or $GWAS_POSTGWAS_REFERENCE_ROOT (no default). Each .bed/.bim/.fam must exist and,
    unless `verify_checksum=False`, match its registered SHA256; anything else raises PostGWASInputError.
    """
    registry = _load_registry(Path(registry_path or os.environ.get(REGISTRY_ENV) or _REPOSITORY_REGISTRY))
    root_value = root or os.environ.get(ROOT_ENV)
    if not root_value:
        raise PostGWASInputError(f"no post-GWAS reference root: pass root or set {ROOT_ENV}")
    entry = (registry.get("references") or {}).get(reference_key)
    if not isinstance(entry, dict) or entry.get("kind") != "ld_panel":
        raise PostGWASInputError(f"registry has no LD panel {reference_key!r}")
    metadata = dict(entry.get("metadata") or {})
    if not str(metadata.get("ancestry", "")).strip() or not entry.get("genome_build"):
        raise PostGWASInputError(f"LD panel {reference_key!r} must declare ancestry and genome_build")
    prefix = Path(root_value).expanduser() / entry["prefix"]
    registry_id = str(registry.get("registry_id", "unnamed"))
    reference_id = f"{registry_id}:{reference_key}"
    artifacts = []
    for suffix in _LD_SUFFIXES:
        spec = (entry.get("files") or {}).get(suffix) or {}
        path = Path(f"{prefix}.{suffix}")
        if not path.is_file():
            raise PostGWASInputError(f"LD panel file is missing: {path}")
        if verify_checksum and _sha256(path) != spec.get("sha256"):
            raise PostGWASInputError(f"LD panel file checksum differs from the registry: {path}")
        artifacts.append(ArtifactRefV1(artifact_id=f"{reference_id}:{suffix}", role=f"ld_panel_{suffix}",
                                       uri=path.resolve().as_uri(), sha256=spec["sha256"],
                                       size_bytes=spec.get("size_bytes")))
    identity = ReferenceIdentityV1(
        reference_id=reference_id, name=str(entry["name"]), version=str(entry["version"]),
        genome_build=str(entry["genome_build"]), source_uri=entry.get("source_uri"), artifacts=artifacts,
        metadata={**metadata, "registry_id": registry_id, "review_status": registry.get("review_status", "UNREVIEWED")},
    )
    return prefix.resolve(), identity


def load_gene_reference(
    reference_key: str,
    *,
    registry_path: str | Path | None = None,
    root: str | Path | None = None,
    verify_checksum: bool = True,
) -> tuple[Path, ReferenceIdentityV1]:
    """Return (TSV path, ReferenceIdentityV1) for a registered gene-interval table (and its GTF source).

    The table and its source must exist under the root and match their registered SHA256 (unless
    `verify_checksum=False`); anything else raises PostGWASInputError.
    """
    registry = _load_registry(Path(registry_path or os.environ.get(REGISTRY_ENV) or _REPOSITORY_REGISTRY))
    root_value = root or os.environ.get(ROOT_ENV)
    if not root_value:
        raise PostGWASInputError(f"no post-GWAS reference root: pass root or set {ROOT_ENV}")
    entry = (registry.get("references") or {}).get(reference_key)
    if not isinstance(entry, dict) or entry.get("kind") != "gene_reference" or not entry.get("genome_build"):
        raise PostGWASInputError(f"registry has no gene reference {reference_key!r} with a genome_build")
    registry_id = str(registry.get("registry_id", "unnamed"))
    reference_id = f"{registry_id}:{reference_key}"
    artifacts, paths = [], []
    for role, spec in (("gene_reference", entry), ("gene_reference_source_gtf", entry.get("source") or {})):
        path = Path(root_value).expanduser() / str(spec.get("path", ""))
        if not spec.get("path") or not path.is_file():
            raise PostGWASInputError(f"gene reference file is missing: {path}")
        if verify_checksum and _sha256(path) != spec.get("sha256"):
            raise PostGWASInputError(f"gene reference file checksum differs from the registry: {path}")
        paths.append(path.resolve())
        artifacts.append(ArtifactRefV1(artifact_id=f"{reference_id}:{role}", role=role, uri=path.resolve().as_uri(),
                                       sha256=spec["sha256"], size_bytes=spec.get("size_bytes")))
    identity = ReferenceIdentityV1(
        reference_id=reference_id, name=str(entry["name"]), version=str(entry["version"]),
        genome_build=str(entry["genome_build"]), source_uri=entry.get("source_uri"), artifacts=artifacts,
        metadata={**dict(entry.get("metadata") or {}), "registry_id": registry_id,
                  "review_status": registry.get("review_status", "UNREVIEWED")},
    )
    return paths[0], identity
