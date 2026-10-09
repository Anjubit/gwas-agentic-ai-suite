from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from gwas_build_agent.models import Evidence
from .build_normalizer import normalize_build

KEYS = (
    "genome_assembly", "genome_build", "assembly", "build",
    "reference_genome", "reference_assembly"
)


def _walk(obj: Any, prefix: str = ""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            yield path, key, value
            yield from _walk(value, path)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            yield from _walk(value, f"{prefix}[{i}]")


def read_metadata_evidence(path: str | Path | None) -> tuple[list[Evidence], list[str]]:
    if path is None:
        return [], []
    p = Path(path)
    warnings: list[str] = []
    if not p.exists():
        return [], [f"Metadata file not found: {p}"]
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return [], [f"Could not parse metadata YAML: {exc}"]
    evidence: list[Evidence] = []
    for path_key, key, value in _walk(data):
        if str(key).lower() in KEYS and not isinstance(value, (dict, list)):
            normalized = normalize_build(value)
            if normalized:
                evidence.append(Evidence(
                    source="yaml",
                    field=path_key,
                    value=str(value),
                    normalized_build=normalized,
                    strength="strong",
                ))
    return evidence, warnings


def sidecar_match(summary_path: str | Path, metadata_path: str | Path | None) -> bool | None:
    if metadata_path is None:
        return None
    s = Path(summary_path).name
    m = Path(metadata_path).name
    expected = f"{s}-meta.yaml"
    if m == expected:
        return True
    # Also accept common suffix replacement, e.g. foo.tsv-meta.yaml
    base = s
    for suffix in (".gz", ".bgz", ".bz2", ".xz"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
    return m.startswith(base) or m.startswith(s)
