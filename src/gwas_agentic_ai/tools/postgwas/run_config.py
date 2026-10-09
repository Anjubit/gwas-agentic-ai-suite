"""Versioned post-GWAS run configuration (postgwas_run_config.v1): clumping thresholds and an explicit annotation mode.

The only annotation mode this file can declare is `positional_only` (VEP recorded NOT_RUN). Unknown keys, a missing
or different mode, a non-NOT_RUN VEP status or an empty reason fail closed; nothing falls back to a default.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from gwas_agentic_ai.contracts.base import ReferenceIdentityV1

from .errors import PostGWASInputError
from .references import load_gene_reference

SCHEMA_VERSION = "postgwas_run_config.v1"
_TOP_KEYS = {"schema_version", "config_id", "config_version", "genome_build", "clumping", "annotation"}
_CLUMP_KEYS = {"p1": float, "p2": float, "r2": float, "kb": int}
_ANNOTATION_KEYS = {"mode", "gene_reference_key", "proximity_window", "vep"}


def _exact_keys(value: Any, expected: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != expected:
        found = sorted(value) if isinstance(value, dict) else type(value).__name__
        raise PostGWASInputError(f"{label} must have exactly the keys {sorted(expected)}; found {found}")
    return value


def load_postgwas_run_config(
    path: str | Path, *, registry_path: str | Path | None = None, root: str | Path | None = None
) -> tuple[dict[str, Any], list[ReferenceIdentityV1]]:
    """Return (adapter configuration fragment {genome_build, clumping, annotation}, [gene reference identity])."""
    try:
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise PostGWASInputError(f"cannot read post-GWAS run config {path}: {exc}") from exc
    payload = _exact_keys(payload, _TOP_KEYS, "post-GWAS run config")
    if payload["schema_version"] != SCHEMA_VERSION:
        raise PostGWASInputError(f"{path} is not a {SCHEMA_VERSION} document")
    clumping = _exact_keys(payload["clumping"], set(_CLUMP_KEYS), "clumping")
    for key, kind in _CLUMP_KEYS.items():
        if isinstance(clumping[key], bool) or not isinstance(clumping[key], (int, float) if kind is float else int):
            raise PostGWASInputError(f"clumping.{key} must be a {kind.__name__}")
    annotation = _exact_keys(payload["annotation"], _ANNOTATION_KEYS, "annotation")
    if annotation["mode"] != "positional_only":
        raise PostGWASInputError(f"unsupported annotation mode: {annotation['mode']!r}")
    window = annotation["proximity_window"]
    if isinstance(window, bool) or not isinstance(window, int) or window < 0:
        raise PostGWASInputError("annotation.proximity_window must be a non-negative integer")
    vep = _exact_keys(annotation["vep"], {"status", "reason"}, "annotation.vep")
    if vep["status"] != "NOT_RUN" or not str(vep["reason"] or "").strip():
        raise PostGWASInputError("positional_only requires vep.status NOT_RUN and a non-empty vep.reason")
    gene_path, gene_identity = load_gene_reference(
        str(annotation["gene_reference_key"]), registry_path=registry_path, root=root
    )
    if gene_identity.genome_build != payload["genome_build"]:
        raise PostGWASInputError("gene reference build conflicts with the post-GWAS run config build")
    configuration = {
        "genome_build": payload["genome_build"],
        "clumping": {key: kind(clumping[key]) for key, kind in _CLUMP_KEYS.items()},
        "annotation": {
            "mode": "positional_only",
            "genome_build": payload["genome_build"],
            "gene_reference": str(gene_path),
            "gene_reference_build": gene_identity.genome_build,
            "gene_reference_id": gene_identity.reference_id,
            "proximity_window": window,
            "vep_not_run_reason": str(vep["reason"]).strip(),
        },
    }
    return configuration, [gene_identity]
