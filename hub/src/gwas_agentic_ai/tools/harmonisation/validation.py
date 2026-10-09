"""Artifact and reference validation for the harmonisation boundary."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import unquote, urlparse

import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1

from .errors import HarmonisationArtifactError, HarmonisationInputError


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise HarmonisationInputError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def artifact_ref(path: Path, *, artifact_id: str, role: str) -> ArtifactRefV1:
    resolved = path.resolve()
    if not resolved.is_file():
        raise HarmonisationInputError(f"required file is missing: {resolved}")
    return ArtifactRefV1(
        artifact_id=artifact_id,
        role=role,
        uri=resolved.as_uri(),
        sha256=sha256_file(resolved),
        size_bytes=resolved.stat().st_size,
    )


def file_uri_path(uri: str) -> Path:
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        raise HarmonisationInputError(f"reference artifact must use file URI: {uri}")
    return Path(unquote(parsed.path)).resolve()


def required_reference_paths(bundle_path: Path, *, include_af: bool = False) -> set[Path]:
    """Bundle assets that must be checksummed; the AF VCF only when the palindrome EAF rule is on."""
    try:
        bundle = yaml.safe_load(bundle_path.read_text(encoding="utf-8")) or {}
        raw_paths = [
            bundle["grch37"]["fasta"]["path"],
            bundle["grch37"]["fasta"]["index_path"],
            bundle["grch37"]["dbsnp"]["path"],
            bundle["grch37"]["dbsnp"]["index_path"],
            bundle["chains"]["grch37_to_grch38"]["path"],
        ]
        if include_af:
            raw_paths += [bundle["grch37"]["af"]["path"], bundle["grch37"]["af"]["index_path"]]
    except (OSError, TypeError, KeyError, yaml.YAMLError) as exc:
        raise HarmonisationInputError(f"invalid GRCh37 reference bundle: {exc}") from exc
    return {Path(value).expanduser().resolve() for value in raw_paths}


def verify_reference_registry(
    bundle_path: Path,
    references: list[ReferenceIdentityV1],
    *,
    include_af: bool = False,
) -> None:
    required = required_reference_paths(bundle_path, include_af=include_af)
    registered: dict[Path, str] = {}
    for reference in references:
        for artifact in reference.artifacts:
            path = file_uri_path(artifact.uri)
            if not path.is_file():
                raise HarmonisationInputError(f"registered reference is missing: {path}")
            observed = sha256_file(path)
            if observed != artifact.sha256:
                raise HarmonisationInputError(f"reference checksum mismatch: {path}")
            registered[path] = observed
    missing = sorted(str(path) for path in required - set(registered))
    if missing:
        raise HarmonisationInputError(
            "reference bundle contains required assets absent from the checksummed registry: "
            + ", ".join(missing)
        )


def read_qc_gate(metrics_path: Path, stage_name: str) -> dict:
    """Return one harmoniser QC gate (e.g. drop_gate, reference_mismatch_gate) from
    <prefix>.qc_metrics.json; fail closed when it is missing or malformed."""
    try:
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HarmonisationArtifactError(f"cannot read QC metrics {metrics_path}: {exc}") from exc
    stages = [stage for stage in metrics.get("stages", []) if stage.get("stage") == stage_name]
    if len(stages) != 1 or not isinstance(stages[0].get("details"), dict):
        raise HarmonisationArtifactError(f"QC metrics {metrics_path} must contain exactly one {stage_name} stage")
    gate = stages[0]["details"]
    if not isinstance(gate.get("requires_review"), bool):
        raise HarmonisationArtifactError(f"{stage_name}.requires_review must be a boolean")
    return gate


# Per gate: (fraction, limit, row-count) keys as written by the harmoniser (gwas_pipeline.qc, drop_gate.v1 and
# reference_mismatch_gate.v1). Both gates use the rule requires_review = fraction > limit (strictly greater),
# with fraction = rows / total_rows.
QC_GATE_FIELDS = {
    "drop_gate": ("excluded_fraction", "max_excluded_fraction", "excluded_rows"),
    "reference_mismatch_gate": ("snv_reference_mismatch_fraction", "max_fraction", "snv_reference_mismatch_rows"),
}


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def qc_gate_consistency(gate: dict, stage_name: str) -> dict:
    """Check a stored gate verdict against the gate's own numbers (pure; computes no new scientific value).

    Returns {"status": CONSISTENT | INCONSISTENT | UNCHECKABLE, "detail": str}. INCONSISTENT: the stored
    `requires_review` or fraction contradicts the stored numbers. UNCHECKABLE: the fraction or limit is
    missing or not numeric, so the verdict cannot be verified.
    """
    fraction, limit, rows = QC_GATE_FIELDS[stage_name]
    value, threshold = _number(gate.get(fraction)), _number(gate.get(limit))
    if value is None or threshold is None:
        return {"status": "UNCHECKABLE", "detail": f"{fraction} or {limit} is missing or not numeric"}
    problems = []
    expected = value > threshold
    if gate.get("requires_review") is not expected:
        problems.append(f"stored requires_review={str(gate.get('requires_review')).lower()} but {fraction} "
                        f"{gate[fraction]} {'>' if expected else '<='} {limit} {gate[limit]}")
    count, total = _number(gate.get(rows)), _number(gate.get("total_rows"))
    if count is not None and total is not None and total > 0 and count / total != value:
        problems.append(f"{fraction} {gate[fraction]} != {rows}/total_rows = {gate[rows]}/{gate['total_rows']}")
    if problems:
        return {"status": "INCONSISTENT", "detail": "; ".join(problems)}
    return {"status": "CONSISTENT", "detail": f"requires_review matches {fraction} vs {limit} (strict >)"}


SAMPLE_SIZE_SOURCES = ("per_variant", "study_level_fallback")


def read_sample_size_source(metrics_path: Path) -> str:
    """Return the harmoniser's run-level sample-size source (per_variant | study_level_fallback); fail closed."""
    try:
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HarmonisationArtifactError(f"cannot read QC metrics {metrics_path}: {exc}") from exc
    stages = [stage for stage in metrics.get("stages", []) if stage.get("stage") == "local_normalization"]
    source = (stages[0].get("details") or {}).get("sample_size_source") if len(stages) == 1 else None
    if source not in SAMPLE_SIZE_SOURCES:
        raise HarmonisationArtifactError(
            f"QC metrics {metrics_path} do not report a known sample_size_source (got {source!r})")
    return source


def read_drop_gate(metrics_path: Path) -> dict:
    """Return the harmoniser's DL-003 drop gate (fail closed)."""
    return read_qc_gate(metrics_path, "drop_gate")


def leaked_reference_mismatches(rows: list[dict[str, str]]) -> list[str]:
    """DL-005 hard invariant: REFERENCE_MISMATCH rows must never pass the filter.

    Mismatch rows the harmoniser already excluded do not block the handoff.
    """
    return [
        row["source_row_id"]
        for row in rows
        if row["reference_alignment_status"] == "REFERENCE_MISMATCH"
        and str(row.get("qc_passes_filter", "")).lower() == "true"
    ]
