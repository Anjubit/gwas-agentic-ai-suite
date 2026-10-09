"""Deterministic full-to-analysis-ready filtering at the harmonisation boundary."""

from __future__ import annotations

import csv
import gzip
import io
from pathlib import Path

from .errors import HarmonisationArtifactError

FILTERING_POLICY_ID = "gwas_agentic_ai.harmonisation.analysis_ready"
FILTERING_POLICY_VERSION = "1.0.0"


def row_disposition(row: dict[str, str]) -> str:
    """Return the mutually exclusive governed disposition used by Phase 2B."""

    has_review = (
        row.get("review_buckets", "NA") not in {"", "NA"}
        or row.get("dbsnp_review_status", "none") not in {"", "NA", "none"}
    )
    if has_review:
        return "REVIEW"
    if row.get("qc_passes_filter", "false").lower() != "true":
        return "EXCLUDED"
    return "PASS"


def write_analysis_ready_artifact(
    *,
    output_path: Path,
    columns: list[str],
    full_rows: list[dict[str, str]],
) -> tuple[int, int, int]:
    """Write PASS rows with byte-deterministic gzip metadata and TSV serialization."""

    payload, counts = analysis_ready_gzip_bytes(columns=columns, full_rows=full_rows)
    try:
        output_path.write_bytes(payload)
    except OSError as exc:
        raise HarmonisationArtifactError(
            f"cannot write deterministic analysis-ready artifact {output_path}: {exc}"
        ) from exc
    return counts


def analysis_ready_gzip_bytes(
    *, columns: list[str], full_rows: list[dict[str, str]]
) -> tuple[bytes, tuple[int, int, int]]:
    """Serialize the governed PASS subset deterministically for regeneration checks."""

    dispositions = [row_disposition(row) for row in full_rows]
    analysis_rows = [row for row, disposition in zip(full_rows, dispositions) if disposition == "PASS"]
    excluded = dispositions.count("EXCLUDED")
    review = dispositions.count("REVIEW")
    if len(analysis_rows) + excluded + review != len(full_rows):
        raise HarmonisationArtifactError("analysis-ready row dispositions do not reconcile")

    raw = io.BytesIO()
    try:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text:
                writer = csv.DictWriter(
                    text,
                    fieldnames=columns,
                    delimiter="\t",
                    lineterminator="\n",
                    extrasaction="raise",
                )
                writer.writeheader()
                writer.writerows(analysis_rows)
    except (OSError, csv.Error, ValueError) as exc:
        raise HarmonisationArtifactError(
            f"cannot serialize deterministic analysis-ready artifact: {exc}"
        ) from exc
    return raw.getvalue(), (len(analysis_rows), excluded, review)
