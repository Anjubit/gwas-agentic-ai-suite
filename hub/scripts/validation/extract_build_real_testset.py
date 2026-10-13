#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Stream the GWAS Catalog files (GCST90270927, GCST003766) into the 10,000-row chromosome-1 test extracts.
# Inputs:  --output-dir, optional --limit; network access to the GWAS Catalog FTP
# Outputs: extract TSVs and extraction manifest in --output-dir
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Stream the approved RQ1 GWAS Catalog files into deterministic test subsets.

This script intentionally retains no full remote summary-statistics file. Study X
selects 10,000 valid, unique chr1 author variant IDs, then scans the Catalog
GRCh38 harmonised chr1 block for those preserved IDs. Catalog rsIDs are backfilled
with explicit provenance. Study Y uses its documented author-format columns and
the same validity rules.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import subprocess
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, TextIO


STUDY_X_AUTHOR_URL = (
    "https://ftp.ebi.ac.uk/pub/databases/gwas/summary_statistics/"
    "GCST90270001-GCST90271000/GCST90270927/GCST90270927.tsv.gz"
)
STUDY_X_HARMONISED_URL = (
    "https://ftp.ebi.ac.uk/pub/databases/gwas/summary_statistics/"
    "GCST90270001-GCST90271000/GCST90270927/harmonised/GCST90270927.h.tsv.gz"
)
STUDY_Y_AUTHOR_URL = (
    "https://ftp.ebi.ac.uk/pub/databases/gwas/summary_statistics/"
    "GCST003001-GCST004000/GCST003766/SWB_Full.txt.gz"
)
EXPECTED_REMOTE_BYTES = {
    STUDY_X_AUTHOR_URL: 306_512_157,
    STUDY_X_HARMONISED_URL: 400_479_641,
    STUDY_Y_AUTHOR_URL: 35_719_504,
}
RSID = re.compile(r"rs[0-9]+", re.IGNORECASE)
MISSING = {"", "na", "nan", "null", "."}
FAILED_HARMONISATION_CODES = {"9", "14", "15", "16", "17", "18"}


def _normal_chromosome(value: str | None) -> str:
    text = (value or "").strip().lower()
    return text.removeprefix("chr").lstrip("0") or "0"


def _present(value: str | None) -> bool:
    return (value or "").strip().lower() not in MISSING


def _positive_position(value: str | None) -> bool:
    try:
        return int((value or "").strip()) > 0
    except ValueError:
        return False


def _finite_number(value: str | None) -> float | None:
    try:
        parsed = float((value or "").strip())
    except ValueError:
        return None
    return parsed if parsed == parsed and parsed not in {float("inf"), float("-inf")} else None


def _valid_allele(value: str | None) -> bool:
    return (value or "").strip().upper() in {"A", "C", "G", "T"}


def _valid_numeric_fields(row: dict[str, str], names: tuple[str, ...]) -> bool:
    return all(_finite_number(row.get(name)) is not None for name in names)


def _valid_probability(value: str | None) -> bool:
    parsed = _finite_number(value)
    return parsed is not None and 0.0 <= parsed <= 1.0


@contextmanager
def _remote_gzip_text(url: str) -> Iterator[TextIO]:
    head = subprocess.run(
        ["curl", "--fail", "--silent", "--show-error", "--location", "--head", url],
        check=True,
        capture_output=True,
        text=True,
    )
    lengths = [
        line.split(":", 1)[1].strip()
        for line in head.stdout.splitlines()
        if line.lower().startswith("content-length:")
    ]
    if not lengths or int(lengths[-1]) != EXPECTED_REMOTE_BYTES[url]:
        raise RuntimeError(
            f"remote size changed for {url}: {lengths[-1] if lengths else '<missing>'} "
            f"!= {EXPECTED_REMOTE_BYTES[url]}"
        )
    process = subprocess.Popen(
        ["curl", "--fail", "--silent", "--show-error", "--location", url],
        stdout=subprocess.PIPE,
    )
    assert process.stdout is not None
    try:
        with gzip.GzipFile(fileobj=process.stdout) as compressed:
            with io.TextIOWrapper(compressed, encoding="utf-8-sig", newline="") as text:
                yield text
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=30)


def _write_tsv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_study_x_author(limit: int) -> tuple[list[str], list[dict[str, str]], dict[str, int]]:
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    counters: Counter[str] = Counter()
    with _remote_gzip_text(STUDY_X_AUTHOR_URL) as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = list(reader.fieldnames or [])
        required = {
            "chromosome", "base_pair_location", "variant_id", "effect_allele",
            "other_allele", "beta", "standard_error", "effect_allele_frequency", "p_value",
        }
        if not required.issubset(fields):
            raise RuntimeError(f"Study X author header changed; missing {sorted(required - set(fields))}")
        for row in reader:
            counters["rows_examined"] += 1
            if _normal_chromosome(row.get("chromosome")) != "1":
                counters["not_chr1"] += 1
                continue
            counters["chr1_rows_examined"] += 1
            variant_id = (row.get("variant_id") or "").strip()
            if not variant_id:
                counters["missing_variant_id"] += 1
                continue
            if variant_id in seen:
                counters["duplicate_variant_id"] += 1
                continue
            if not _positive_position(row.get("base_pair_location")):
                counters["invalid_position"] += 1
                continue
            if not (_valid_allele(row.get("effect_allele")) and _valid_allele(row.get("other_allele"))):
                counters["invalid_allele"] += 1
                continue
            if not _valid_numeric_fields(row, ("beta", "standard_error")):
                counters["invalid_effect_statistic"] += 1
                continue
            if not _valid_probability(row.get("effect_allele_frequency")):
                counters["invalid_eaf"] += 1
                continue
            if not _valid_probability(row.get("p_value")):
                counters["invalid_p_value"] += 1
                continue
            seen.add(variant_id)
            rows.append(row)
            if len(rows) == limit:
                break
    if len(rows) != limit:
        raise RuntimeError(f"Study X supplied only {len(rows)} valid unique chr1 rows; expected {limit}")
    counters["selected"] = len(rows)
    return fields, rows, dict(counters)


def extract_study_x_harmonised(
    selected_variant_ids: list[str],
) -> tuple[list[str], list[dict[str, str]], dict[str, object]]:
    targets = set(selected_variant_ids)
    found: dict[str, dict[str, str]] = {}
    counters: Counter[str] = Counter()
    hm_conversion_values: Counter[str] = Counter()
    hm_codes: Counter[str] = Counter()
    started_chr1 = False
    with _remote_gzip_text(STUDY_X_HARMONISED_URL) as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = list(reader.fieldnames or [])
        required = {
            "chromosome", "base_pair_location", "rsid", "hm_coordinate_conversion", "hm_code"
        }
        if not required.issubset(fields):
            raise RuntimeError(
                f"Study X harmonised header changed; missing {sorted(required - set(fields))}"
            )
        for row in reader:
            counters["rows_examined"] += 1
            chromosome = _normal_chromosome(row.get("chromosome"))
            if chromosome == "1":
                started_chr1 = True
                counters["chr1_rows_examined"] += 1
            elif started_chr1:
                counters["stopped_at_chr1_end"] = 1
                break
            else:
                continue
            variant_id = (row.get("variant_id") or "").strip()
            if variant_id not in targets:
                continue
            if variant_id in found:
                counters["duplicate_target_variant_id"] += 1
                continue
            found[variant_id] = row
            if not RSID.fullmatch((row.get("rsid") or "").strip()):
                counters["matched_missing_or_invalid_rsid"] += 1
            coordinate_conversion = (row.get("hm_coordinate_conversion") or "").strip() or "<MISSING>"
            hm_code = (row.get("hm_code") or "").strip() or "<MISSING>"
            hm_conversion_values[coordinate_conversion] += 1
            hm_codes[hm_code] += 1
            if not _present(row.get("chromosome")) or not _positive_position(row.get("base_pair_location")):
                counters["matched_missing_harmonised_coordinate"] += 1
            if hm_code in FAILED_HARMONISATION_CODES:
                counters["matched_failed_harmonisation_code"] += 1
            if len(found) == len(targets):
                counters["stopped_when_all_found"] = 1
                break
    ordered = [found[variant_id] for variant_id in selected_variant_ids if variant_id in found]
    missing = [variant_id for variant_id in selected_variant_ids if variant_id not in found]
    counters["matched"] = len(ordered)
    counters["missing"] = len(missing)
    counters.setdefault("matched_missing_harmonised_coordinate", 0)
    counters.setdefault("matched_failed_harmonisation_code", 0)
    counters.setdefault("matched_missing_or_invalid_rsid", 0)
    return fields, ordered, {
        **dict(counters),
        "unmatched_variant_ids": missing,
        "hm_coordinate_conversion_counts": dict(sorted(hm_conversion_values.items())),
        "hm_code_counts": dict(sorted(hm_codes.items())),
    }


def extract_study_y(limit: int) -> tuple[list[str], list[dict[str, str]], dict[str, int]]:
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    counters: Counter[str] = Counter()
    with _remote_gzip_text(STUDY_Y_AUTHOR_URL) as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = list(reader.fieldnames or [])
        required = {"MarkerName", "CHR", "POS", "A1", "A2", "EAF", "Beta", "SE", "Pval"}
        if not required.issubset(fields):
            raise RuntimeError(f"Study Y header changed; missing {sorted(required - set(fields))}")
        for row in reader:
            counters["rows_examined"] += 1
            if _normal_chromosome(row.get("CHR")) != "1":
                counters["not_chr1"] += 1
                continue
            counters["chr1_rows_examined"] += 1
            rsid = (row.get("MarkerName") or "").strip().lower()
            if not RSID.fullmatch(rsid):
                counters["invalid_rsid"] += 1
                continue
            if rsid in seen:
                counters["duplicate_rsid"] += 1
                continue
            if not _positive_position(row.get("POS")):
                counters["invalid_position"] += 1
                continue
            if not (_valid_allele(row.get("A1")) and _valid_allele(row.get("A2"))):
                counters["invalid_allele"] += 1
                continue
            if not _valid_numeric_fields(row, ("Beta", "SE")):
                counters["invalid_effect_statistic"] += 1
                continue
            if not (_valid_probability(row.get("EAF")) and _valid_probability(row.get("Pval"))):
                counters["invalid_probability"] += 1
                continue
            seen.add(rsid)
            rows.append(row)
            if len(rows) == limit:
                break
    if len(rows) != limit:
        raise RuntimeError(f"Study Y supplied only {len(rows)} valid unique chr1 rsIDs; expected {limit}")
    counters["selected"] = len(rows)
    return fields, rows, dict(counters)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=10_000)
    args = parser.parse_args()
    if args.limit <= 0 or args.limit % 2:
        parser.error("--limit must be a positive even integer")
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)

    x_fields, x_rows, x_counts = extract_study_x_author(args.limit)
    selected_variant_ids = [(row["variant_id"] or "").strip() for row in x_rows]
    h_fields, h_rows, h_counts = extract_study_x_harmonised(selected_variant_ids)

    y_fields, y_rows, y_counts = extract_study_y(args.limit)
    harmonised_by_variant_id = {(row["variant_id"] or "").strip(): row for row in h_rows}

    paths = {
        "study_x37_raw": output / "study_x37_raw_chr1_10000.tsv",
        "study_x37_controlled": output / "study_x37_controlled_chr1_10000.tsv",
        "study_x38_controlled": output / "study_x38_controlled_chr1_10000.tsv",
        "study_y_author_grch37": output / "study_y_author_chr1_10000.tsv",
        "study_x_rsid_only": output / "study_x_rsid_only.tsv",
        "study_x_mixed_build": output / "study_x_mixed_build_50_50.tsv",
    }
    _write_tsv(paths["study_x37_raw"], x_fields, x_rows)
    _write_tsv(paths["study_y_author_grch37"], y_fields, y_rows)

    controlled_fields = list(x_fields) + ["rsid", "rsid_provenance", "catalog_hm_coordinate_conversion", "catalog_hm_code"]
    controlled_x37: list[dict[str, str]] = []
    controlled_x38: list[dict[str, str]] = []
    for author_row in x_rows:
        variant_id = (author_row["variant_id"] or "").strip()
        harmonised = harmonised_by_variant_id.get(variant_id)
        rsid = ((harmonised or {}).get("rsid") or "NA").strip() or "NA"
        base = {
            **author_row,
            "rsid": rsid,
            "rsid_provenance": "CATALOG_HARMONISED_BACKFILL" if RSID.fullmatch(rsid) else "UNAVAILABLE",
            "catalog_hm_coordinate_conversion": ((harmonised or {}).get("hm_coordinate_conversion") or "NA").strip() or "NA",
            "catalog_hm_code": ((harmonised or {}).get("hm_code") or "NA").strip() or "NA",
        }
        controlled_x37.append(base)
        x38 = dict(base)
        x38["chromosome"] = ((harmonised or {}).get("chromosome") or "NA").strip() or "NA"
        x38["base_pair_location"] = ((harmonised or {}).get("base_pair_location") or "NA").strip() or "NA"
        controlled_x38.append(x38)
    _write_tsv(paths["study_x37_controlled"], controlled_fields, controlled_x37)
    _write_tsv(paths["study_x38_controlled"], controlled_fields, controlled_x38)

    rsid_only_fields = [
        field for field in controlled_fields if field not in {"chromosome", "base_pair_location"}
    ]
    _write_tsv(
        paths["study_x_rsid_only"],
        rsid_only_fields,
        [{field: row[field] for field in rsid_only_fields} for row in controlled_x37],
    )

    half = args.limit // 2
    grch38_indices = [
        index
        for index, row in enumerate(controlled_x38)
        if _normal_chromosome(row.get("chromosome")) == "1"
        and _positive_position(row.get("base_pair_location"))
    ][:half]
    if len(grch38_indices) != half:
        raise RuntimeError(
            f"mixed case requires {half} matched GRCh38 coordinates; found {len(grch38_indices)}"
        )
    grch38_index_set = set(grch38_indices)
    mixed_rows: list[dict[str, str]] = []
    for index, x37_row in enumerate(controlled_x37):
        mixed = dict(x37_row)
        if index in grch38_index_set:
            mixed["chromosome"] = controlled_x38[index]["chromosome"]
            mixed["base_pair_location"] = controlled_x38[index]["base_pair_location"]
        mixed_rows.append(mixed)
    _write_tsv(paths["study_x_mixed_build"], controlled_fields, mixed_rows)

    manifest = {
        "schema_version": "build_real_extraction.v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "selection_rule": {
            "study_x_author": (
                "first 10000 source-order chr1 rows with unique source variant_id, positive integer position, "
                "ACGT alleles, finite beta/SE, EAF and p-value in [0,1]"
            ),
            "study_x_harmonised": (
                "join the same source variant_ids in the sorted harmonised chr1 block until all are found or "
                "chr1 ends; backfill Catalog rsID with CATALOG_HARMONISED_BACKFILL provenance; preserve all "
                "author rows and use harmonised chromosome/base_pair_location without fallback"
            ),
            "study_y_author": (
                "first 10000 source-order chr1 rows satisfying the same validity conditions under "
                "the documented MarkerName/CHR/POS/A1/A2/EAF/Beta/SE/Pval mapping"
            ),
            "x37_raw": "exact selected author columns and values; no rsID augmentation",
            "rsid_only": "controlled Study X37 subset with chromosome and base_pair_location removed",
            "mixed_build": (
                "the first 5000 source-order rows with an observed Catalog harmonised coordinate receive "
                "their GRCh38 coordinates; all other rows retain GRCh37 coordinates; every non-coordinate "
                "field and all 10000 source rows remain unchanged"
            ),
        },
        "sources": {
            "study_x_author": {"url": STUDY_X_AUTHOR_URL, "size_bytes": EXPECTED_REMOTE_BYTES[STUDY_X_AUTHOR_URL]},
            "study_x_harmonised": {
                "url": STUDY_X_HARMONISED_URL,
                "size_bytes": EXPECTED_REMOTE_BYTES[STUDY_X_HARMONISED_URL],
            },
            "study_y_author": {"url": STUDY_Y_AUTHOR_URL, "size_bytes": EXPECTED_REMOTE_BYTES[STUDY_Y_AUTHOR_URL]},
        },
        "counts": {
            "study_x_author": x_counts,
            "study_x_harmonised": h_counts,
            "study_y_author": y_counts,
            "mixed_grch37_rows": half,
            "mixed_grch38_rows": args.limit - half,
            "mixed_unmatched_rows_retained_as_grch37": h_counts["missing"],
        },
        "artifacts": {},
    }
    for case, path in paths.items():
        manifest["artifacts"][case] = {
            "path": path.relative_to(output.parent.parent.parent).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": _sha256(path),
            "row_count": args.limit,
        }
    manifest_path = output / "extraction_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
