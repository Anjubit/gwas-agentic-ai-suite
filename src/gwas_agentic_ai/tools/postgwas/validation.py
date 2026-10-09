"""Pre-execution validation for the Phase 2B to Phase 2C boundary."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import unquote, urlparse

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.sumstats import CanonicalSumstatsV1
from gwas_agentic_ai.tools.harmonisation.analysis_ready import (
    analysis_ready_gzip_bytes,
    row_disposition,
)

from .errors import PostGWASArtifactError, PostGWASInputError

MISSING = {"", ".", "NA", "N/A", "NULL", "NONE"}
DNA_ALLELE = re.compile(r"^[ACGT]+$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise PostGWASInputError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def file_uri_path(uri: str) -> Path:
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        raise PostGWASInputError(f"artifact must use a file URI: {uri}")
    return Path(unquote(parsed.path)).resolve()


def verify_artifact(path: Path, expected: ArtifactRefV1, role: str) -> None:
    resolved = path.resolve()
    if not resolved.is_file():
        raise PostGWASInputError(f"{role} is missing: {resolved}")
    if file_uri_path(expected.uri) != resolved:
        raise PostGWASInputError(f"{role} URI does not identify the supplied path")
    observed = sha256_file(resolved)
    if observed != expected.sha256:
        raise PostGWASInputError(f"{role} SHA256 mismatch")
    if expected.size_bytes is not None and resolved.stat().st_size != expected.size_bytes:
        raise PostGWASInputError(f"{role} byte-size mismatch")


def verify_json_contract(path: Path, expected: Any, role: str) -> None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PostGWASInputError(f"cannot read {role}: {exc}") from exc
    if payload != expected.model_dump(mode="json", exclude_none=False):
        raise PostGWASInputError(f"serialized {role} does not match the supplied contract")


def open_rows(path: Path) -> tuple[list[str], Iterator[dict[str, str]]]:
    opener = gzip.open if path.name.endswith((".gz", ".bgz")) else open
    try:
        handle = opener(path, "rt", encoding="utf-8", newline="")
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None:
            handle.close()
            raise PostGWASInputError("canonical artifact has no header")
    except OSError as exc:
        raise PostGWASInputError(f"cannot read canonical artifact: {exc}") from exc

    def rows() -> Iterator[dict[str, str]]:
        try:
            yield from reader
        finally:
            handle.close()

    return list(reader.fieldnames), rows()


def validate_canonical_rows(path: Path, *, require_ref_alt: bool) -> tuple[int, list[str]]:
    headers, rows = open_rows(path)
    required = {
        "source_row_id", "snp_id", "chr", "pos", "effect_allele",
        "other_allele", "pvalue", "genome_build",
    }
    missing = sorted(required - set(headers))
    if missing:
        raise PostGWASInputError(
            "Phase 2B canonical artifact is missing required fields: " + ", ".join(missing)
        )
    identifiers: set[str] = set()
    row_ids: set[str] = set()
    count = 0
    for line_number, row in enumerate(rows, start=2):
        count += 1
        row_id = row.get("source_row_id", "").strip()
        identifier = row.get("snp_id", "").strip()
        if row_id.upper() in MISSING or row_id in row_ids:
            raise PostGWASInputError(f"missing or duplicate source_row_id at line {line_number}")
        if identifier.upper() in MISSING:
            raise PostGWASInputError(f"canonical snp_id is missing at line {line_number}")
        if identifier in identifiers:
            raise PostGWASInputError(f"duplicate canonical snp_id {identifier!r}")
        row_ids.add(row_id)
        identifiers.add(identifier)
        if row.get("qc_passes_filter") and row["qc_passes_filter"].strip().lower() != "true":
            raise PostGWASInputError(f"non-passing harmonisation row at line {line_number}")
        if row.get("review_buckets", "").strip().upper() not in MISSING:
            raise PostGWASInputError(f"review-required harmonisation row at line {line_number}")
        if require_ref_alt:
            ref = row.get("reference_allele", "").strip().upper()
            alt = row.get("alternate_allele", "").strip().upper()
            if ref in MISSING or alt in MISSING or not DNA_ALLELE.fullmatch(ref) or not DNA_ALLELE.fullmatch(alt):
                raise PostGWASInputError(
                    f"local VEP requires approved genomic REF/ALT at line {line_number}; EA/OA are not substitutes"
                )
            if ref == alt:
                raise PostGWASInputError(f"identical REF/ALT at line {line_number}")
    if count == 0:
        raise PostGWASInputError("canonical artifact has no rows")
    return count, headers


def validate_analysis_ready_lineage(
    *,
    full_path: Path,
    analysis_ready_path: Path,
    full_contract: CanonicalSumstatsV1,
    analysis_ready_contract: CanonicalSumstatsV1,
) -> None:
    """Prove H2 is exactly the governed deterministic PASS derivative of H1."""

    full_headers, full_iterator = open_rows(full_path)
    ready_headers, ready_iterator = open_rows(analysis_ready_path)
    full_rows = list(full_iterator)
    ready_rows = list(ready_iterator)
    if len(full_rows) != full_contract.row_count:
        raise PostGWASInputError("full canonical row count differs from its contract")
    if full_headers != full_contract.columns:
        raise PostGWASInputError("full canonical columns differ from its contract")
    if ready_headers != analysis_ready_contract.columns:
        raise PostGWASInputError("analysis-ready columns differ from its contract")
    if ready_headers != full_headers:
        raise PostGWASInputError("analysis-ready columns differ from the full canonical artifact")

    dispositions = [row_disposition(row) for row in full_rows]
    observed_counts = (
        dispositions.count("PASS"),
        dispositions.count("EXCLUDED"),
        dispositions.count("REVIEW"),
    )
    declared_counts = (
        full_contract.included_rows,
        full_contract.excluded_rows,
        full_contract.review_rows,
    )
    if observed_counts != declared_counts:
        raise PostGWASInputError("full canonical row dispositions do not reconcile with its contract")

    expected_rows = [
        row for row, disposition in zip(full_rows, dispositions) if disposition == "PASS"
    ]
    if ready_rows != expected_rows:
        raise PostGWASInputError(
            "analysis-ready rows are not the exact ordered PASS derivative of the full artifact"
        )
    full_ids = [row.get("source_row_id", "") for row in full_rows]
    ready_ids = [row.get("source_row_id", "") for row in ready_rows]
    if (
        not all(full_ids)
        or len(full_ids) != len(set(full_ids))
        or not all(ready_ids)
        or len(ready_ids) != len(set(ready_ids))
        or not set(ready_ids).issubset(set(full_ids))
    ):
        raise PostGWASInputError("analysis-ready source_row_id lineage cannot be established")

    lineage = analysis_ready_contract.analysis_ready_lineage
    assert lineage is not None
    if (
        lineage.input_row_count != len(full_rows)
        or lineage.analysis_ready_row_count != len(ready_rows)
        or lineage.excluded_row_count != observed_counts[1]
        or lineage.review_row_count != observed_counts[2]
    ):
        raise PostGWASInputError("analysis-ready lineage row counts do not reconcile")

    regenerated, _ = analysis_ready_gzip_bytes(columns=full_headers, full_rows=full_rows)
    regenerated_sha256 = hashlib.sha256(regenerated).hexdigest()
    if regenerated_sha256 != analysis_ready_contract.data_artifact.sha256:
        raise PostGWASInputError("analysis-ready deterministic regeneration SHA256 mismatch")


def reference_artifacts(references: list[ReferenceIdentityV1]) -> dict[Path, tuple[ArtifactRefV1, ReferenceIdentityV1]]:
    registered: dict[Path, tuple[ArtifactRefV1, ReferenceIdentityV1]] = {}
    for reference in references:
        for artifact in reference.artifacts:
            path = file_uri_path(artifact.uri)
            verify_artifact(path, artifact, f"reference {reference.reference_id}")
            registered[path] = (artifact, reference)
    return registered


def require_registered_file(
    path: Path,
    registered: dict[Path, tuple[ArtifactRefV1, ReferenceIdentityV1]],
    role: str,
) -> tuple[ArtifactRefV1, ReferenceIdentityV1]:
    resolved = path.resolve()
    try:
        return registered[resolved]
    except KeyError as exc:
        raise PostGWASInputError(f"{role} is absent from the checksummed reference registry: {resolved}") from exc


def artifact_ref(path: Path, *, artifact_id: str, role: str) -> ArtifactRefV1:
    resolved = path.resolve()
    if not resolved.is_file():
        raise PostGWASArtifactError(f"expected output is missing: {resolved}")
    return ArtifactRefV1(
        artifact_id=artifact_id,
        role=role,
        uri=resolved.as_uri(),
        sha256=sha256_file(resolved),
        size_bytes=resolved.stat().st_size,
    )
