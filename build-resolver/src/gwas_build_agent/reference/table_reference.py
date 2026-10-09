from __future__ import annotations

import gzip
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from gwas_build_agent.exceptions import ReferenceError
from gwas_build_agent.reference.provider import (
    Coordinate,
    ReferenceLookupResult,
    normalize_chrom,
    normalize_variant_id,
)
from gwas_build_agent.tools.io_utils import open_text

# Alias order is intentional. In references containing both SNPID and rsID,
# such as the 1KG/dbSNP tables, rsID must be selected for GWAS rsID lookup.
VARIANT_ALIASES = (
    "rsid",
    "rs_id",
    "variant_id",
    "snp",
    "id",
    "snpid",
)
CHROMOSOME_ALIASES = ("chromosome", "chr", "chrom", "chromosome_name")
POSITION_ALIASES = (
    "position",
    "pos",
    "bp",
    "base_pair_location",
    "base_pair_position",
)


def _normalize_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _choose_column(fields: list[str], aliases: tuple[str, ...], kind: str) -> int:
    normalized = {_normalize_header(field): index for index, field in enumerate(fields)}
    for alias in aliases:
        if alias in normalized:
            return normalized[alias]
    raise ReferenceError(
        f"Reference table is missing a required {kind} column. "
        f"Observed columns: {', '.join(fields)}"
    )


def _parse_position(value: str) -> int | None:
    text = value.strip()
    try:
        position = int(text)
    except ValueError:
        try:
            numeric = float(text)
        except ValueError:
            return None
        if not math.isfinite(numeric) or not numeric.is_integer():
            return None
        position = int(numeric)
    return position if position > 0 else None


ROW_VALID, ROW_NO_VARIANT_ID, ROW_MALFORMED = "valid", "no_variant_id", "malformed"


@dataclass(frozen=True)
class _Layout:
    fields: list[str]
    variant_index: int
    chromosome_index: int
    position_index: int

    @property
    def required_index(self) -> int:
        return max(
            self.variant_index,
            self.chromosome_index,
            self.position_index,
        )


class TabularReferenceProvider:
    """One-pass provider for local tab-delimited text or gzip references."""

    provider_type = "raw_table"

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def __enter__(self) -> "TabularReferenceProvider":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        return None

    def _open(self):
        try:
            return open_text(self.path)
        except (OSError, EOFError, gzip.BadGzipFile) as exc:
            raise ReferenceError(
                f"Could not open reference table {self.path}: {exc}"
            ) from exc

    def _read_layout(self, handle: TextIO) -> _Layout:
        for line in handle:
            text = line.rstrip("\r\n")
            if not text or text.startswith("##"):
                continue
            candidate = text.lstrip("#")
            if "\t" not in candidate:
                raise ReferenceError(
                    "Reference table must be tab-delimited and contain a header: "
                    f"{self.path}"
                )
            fields = candidate.split("\t")
            return _Layout(
                fields=fields,
                variant_index=_choose_column(
                    fields, VARIANT_ALIASES, "variant identifier"
                ),
                chromosome_index=_choose_column(
                    fields, CHROMOSOME_ALIASES, "chromosome"
                ),
                position_index=_choose_column(fields, POSITION_ALIASES, "position"),
            )
        raise ReferenceError(f"Reference table is empty or has no header: {self.path}")

    @staticmethod
    def _parse_row(
        line: str,
        layout: _Layout,
    ) -> tuple[str, str, int] | None:
        status, parsed = TabularReferenceProvider._classify_row(line, layout)
        return parsed if status == ROW_VALID else None

    @staticmethod
    def _classify_row(
        line: str,
        layout: _Layout,
    ) -> tuple[str, tuple[str, str, int] | None]:
        """ROW_VALID with (id, chrom, pos); ROW_NO_VARIANT_ID when only the ID is empty; else ROW_MALFORMED."""
        fields = line.rstrip("\r\n").split("\t")
        if len(fields) <= layout.required_index:
            return ROW_MALFORMED, None
        variant_id = normalize_variant_id(fields[layout.variant_index])
        chromosome = normalize_chrom(fields[layout.chromosome_index])
        position = _parse_position(fields[layout.position_index])
        if chromosome is None or position is None:
            return ROW_MALFORMED, None
        if not variant_id:
            return ROW_NO_VARIANT_ID, None
        return ROW_VALID, (variant_id, chromosome, position)

    def lookup(
        self,
        variant_ids: set[str],
        coordinates: set[Coordinate],
    ) -> ReferenceLookupResult:
        requested_ids = {
            normalize_variant_id(variant_id)
            for variant_id in variant_ids
            if normalize_variant_id(variant_id)
        }
        requested_coordinates = set(coordinates)
        result = ReferenceLookupResult(
            provider_type=self.provider_type,
            source_path=str(self.path),
        )
        if not requested_ids and not requested_coordinates:
            return result

        try:
            with self._open() as handle:
                layout = self._read_layout(handle)
                for line in handle:
                    if not line.strip() or line.startswith("#"):
                        continue
                    result.rows_scanned += 1
                    status, parsed = self._classify_row(line, layout)
                    if status == ROW_NO_VARIANT_ID:
                        result.skipped_no_variant_id_rows += 1
                        continue
                    if parsed is None:
                        result.malformed_rows += 1
                        continue
                    result.valid_rows += 1
                    variant_id, chromosome, position = parsed
                    coordinate = (chromosome, position)
                    if variant_id in requested_ids:
                        result.id_coordinates.setdefault(variant_id, set()).add(
                            coordinate
                        )
                    if coordinate in requested_coordinates:
                        result.coordinates_found.add(coordinate)
        except ReferenceError:
            raise
        except (OSError, EOFError, UnicodeError, gzip.BadGzipFile) as exc:
            raise ReferenceError(
                f"Invalid or corrupt reference table {self.path}: {exc}"
            ) from exc
        if result.valid_rows == 0:
            raise ReferenceError(
                f"Reference table contains no valid variant rows: {self.path}"
            )
        return result
