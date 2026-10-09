"""Deterministic inspection and canonicalisation of GWAS summary statistics."""

from __future__ import annotations

import csv
import gzip
import re
from pathlib import Path
from typing import Iterable, Iterator, TextIO

from gwas_postgwas.exceptions import InputValidationError
from gwas_postgwas.io.schemas import (
    CanonicalVariant,
    ColumnMapping,
    InspectionResult,
    ValidationIssue,
    normalize_genome_build,
)


COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "chromosome": ("chromosome", "chrom", "chr", "#chrom"),
    "position": ("base_pair_location", "position", "pos", "bp"),
    "variant_id": ("variant_id", "rsid", "snp", "snpid", "markername"),
    "effect_allele": ("effect_allele", "ea", "a1", "alt"),
    "other_allele": ("other_allele", "nea", "oa", "a2", "ref"),
    "p_value": ("p_value", "p", "pval", "pvalue"),
    "reference_allele": ("reference_allele", "ref_allele", "reference", "ref"),
    "alternate_allele": ("alternate_allele", "alt_allele", "alternate", "alt"),
}

REQUIRED_CANONICAL_COLUMNS = (
    "chromosome",
    "position",
    "variant_id",
    "effect_allele",
    "other_allele",
    "p_value",
)

_ALLELE_PATTERN = re.compile(r"^[ACGTN-]+$", re.IGNORECASE)


def open_text(path: Path) -> TextIO:
    if path.name.lower().endswith((".gz", ".bgz")):
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


def normalize_chromosome(value: str) -> str:
    text = str(value).strip()
    if text.lower().startswith("chr"):
        text = text[3:]
    upper = text.upper()
    if upper == "M":
        upper = "MT"
    if upper in {str(index) for index in range(1, 23)} | {"X", "Y", "MT"}:
        return upper
    raise ValueError(f"Unsupported chromosome: {value!r}")


def _normalized_header(value: str) -> str:
    return value.strip().lower().replace("-", "_").replace(" ", "_")


def detect_delimiter(sample: str) -> str:
    first_data_line = next((line for line in sample.splitlines() if line.strip()), "")
    if "\t" in first_data_line:
        return "\t"
    try:
        return csv.Sniffer().sniff(sample, delimiters="\t,;").delimiter
    except csv.Error as exc:
        raise InputValidationError("Unable to detect a tabular delimiter") from exc


def resolve_column_mapping(
    headers: Iterable[str], overrides: dict[str, str] | None = None
) -> ColumnMapping:
    original = list(headers)
    by_normalized = {_normalized_header(column): column for column in original}
    overrides = overrides or {}
    resolved: dict[str, str | None] = {}

    for canonical, aliases in COLUMN_ALIASES.items():
        override = overrides.get(canonical)
        if override:
            if override not in original:
                raise InputValidationError(
                    f"Configured column {override!r} for {canonical} is absent"
                )
            resolved[canonical] = override
            continue
        resolved[canonical] = next(
            (by_normalized[alias] for alias in aliases if alias in by_normalized), None
        )

    missing = [name for name in REQUIRED_CANONICAL_COLUMNS if not resolved[name]]
    if missing:
        raise InputValidationError(
            "Missing required canonical columns: " + ", ".join(missing)
        )

    return ColumnMapping(**resolved)  # type: ignore[arg-type]


def _parse_variant(row: dict[str, str], mapping: ColumnMapping, build) -> CanonicalVariant:
    chromosome = normalize_chromosome(row[mapping.chromosome])
    position = int(row[mapping.position])
    if position <= 0:
        raise ValueError("position must be a positive 1-based integer")
    variant_id = row[mapping.variant_id].strip()
    if not variant_id:
        raise ValueError("variant identifier is empty")
    effect = row[mapping.effect_allele].strip().upper()
    other = row[mapping.other_allele].strip().upper()
    if not effect or not other or not _ALLELE_PATTERN.fullmatch(effect) or not _ALLELE_PATTERN.fullmatch(other):
        raise ValueError("alleles must be non-empty DNA allele strings")
    p_value = float(row[mapping.p_value])
    if not 0.0 <= p_value <= 1.0:
        raise ValueError("p-value must be between 0 and 1")

    def optional(column: str | None) -> str | None:
        if not column:
            return None
        value = row.get(column, "").strip().upper()
        return value or None

    return CanonicalVariant(
        chromosome=chromosome,
        position=position,
        variant_id=variant_id,
        effect_allele=effect,
        other_allele=other,
        p_value=p_value,
        genome_build=build,
        reference_allele=optional(mapping.reference_allele),
        alternate_allele=optional(mapping.alternate_allele),
    )


def read_variants(
    path: str | Path,
    genome_build: str,
    column_overrides: dict[str, str] | None = None,
) -> tuple[list[CanonicalVariant], ColumnMapping, str, list[str]]:
    input_path = Path(path)
    if not input_path.is_file():
        raise InputValidationError(f"Summary-statistics file not found: {input_path}")
    build = normalize_genome_build(genome_build)
    with open_text(input_path) as handle:
        sample = handle.read(65536)
        if not sample.strip():
            raise InputValidationError("Summary-statistics file is empty")
        delimiter = detect_delimiter(sample)
        handle.seek(0)
        reader = csv.DictReader(handle, delimiter=delimiter)
        if not reader.fieldnames:
            raise InputValidationError("Summary-statistics header is missing")
        mapping = resolve_column_mapping(reader.fieldnames, column_overrides)
        variants: list[CanonicalVariant] = []
        errors: list[str] = []
        for row_number, row in enumerate(reader, start=2):
            try:
                variants.append(_parse_variant(row, mapping, build))
            except (KeyError, TypeError, ValueError) as exc:
                errors.append(f"row {row_number}: {exc}")
    return variants, mapping, delimiter, errors


def inspect_summary_statistics(
    path: str | Path,
    genome_build: str,
    column_overrides: dict[str, str] | None = None,
) -> InspectionResult:
    input_path = Path(path)
    try:
        variants, mapping, delimiter, parse_errors = read_variants(
            input_path, genome_build, column_overrides
        )
        identifiers = [variant.variant_id for variant in variants]
        duplicate_count = len(identifiers) - len(set(identifiers))
        issues = [
            ValidationIssue("invalid_row", error)
            for error in parse_errors[:100]
        ]
        if len(parse_errors) > 100:
            issues.append(
                ValidationIssue(
                    "additional_invalid_rows",
                    f"{len(parse_errors) - 100} additional invalid rows omitted",
                )
            )
        if duplicate_count:
            issues.append(
                ValidationIssue(
                    "duplicate_variant_id",
                    f"{duplicate_count} duplicate variant identifiers detected",
                )
            )
        valid = not issues and bool(variants)
        return InspectionResult(
            status="VALID" if valid else "INVALID",
            valid=valid,
            input_path=str(input_path.resolve()),
            genome_build=normalize_genome_build(genome_build).value,
            delimiter="tab" if delimiter == "\t" else delimiter,
            columns=list(dict.fromkeys(value for value in mapping.to_dict().values() if value)),
            column_mapping=mapping.to_dict(),
            rows_read=len(variants) + len(parse_errors),
            valid_rows=len(variants),
            duplicate_variant_ids=duplicate_count,
            issues=issues,
        )
    except (InputValidationError, OSError, ValueError) as exc:
        return InspectionResult(
            status="INVALID",
            valid=False,
            input_path=str(input_path.resolve()),
            genome_build=str(genome_build),
            issues=[ValidationIssue("input_error", str(exc))],
        )


def require_valid_variants(
    path: str | Path,
    genome_build: str,
    column_overrides: dict[str, str] | None = None,
) -> list[CanonicalVariant]:
    inspection = inspect_summary_statistics(path, genome_build, column_overrides)
    if not inspection.valid:
        messages = "; ".join(issue.message for issue in inspection.issues)
        raise InputValidationError(messages)
    variants, _, _, _ = read_variants(path, genome_build, column_overrides)
    return variants


def write_plink_clump_input(variants: Iterable[CanonicalVariant], path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["SNP", "CHR", "BP", "P"])
        for variant in variants:
            writer.writerow(
                [variant.variant_id, variant.chromosome, variant.position, variant.p_value]
            )
    return output
