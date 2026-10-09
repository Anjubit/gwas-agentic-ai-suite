from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from gwas_build_agent.exceptions import ReferenceError

Coordinate = tuple[str, int]
SQLITE_SIGNATURE = b"SQLite format 3\x00"
SQLITE_SUFFIXES = (".sqlite", ".sqlite3", ".db")
RAW_TEXT_SUFFIXES = (".tsv", ".txt")
RAW_GZIP_SUFFIXES = (
    ".tsv.gz",
    ".txt.gz",
    ".tsv.bgz",
    ".txt.bgz",
    ".bgz",
)
GZIP_SIGNATURE = b"\x1f\x8b"
POSITION_INDEX_SIGNATURE = b"GBAIDX1\n"


def normalize_chrom(value: object) -> str | None:
    """Normalize common human chromosome labels for exact comparison."""

    if value is None:
        return None
    text = str(value).strip().lower()
    if text.startswith("chr"):
        text = text[3:]
    mapping = {
        "23": "X",
        "24": "Y",
        "25": "XY",
        "26": "MT",
        "m": "MT",
        "mt": "MT",
    }
    if text in mapping:
        return mapping[text]
    if text in {str(i) for i in range(1, 23)}:
        return text
    if text.upper() in {"X", "Y", "XY", "MT"}:
        return text.upper()
    return None


def normalize_variant_id(value: object) -> str:
    """Normalize a lookup key without inferring variant identity."""

    return str(value or "").strip().lower()


@dataclass
class ReferenceLookupResult:
    """Small in-memory subset returned by one provider scan/query."""

    id_coordinates: dict[str, set[Coordinate]] = field(default_factory=dict)
    coordinates_found: set[Coordinate] = field(default_factory=set)
    provider_type: str = ""
    source_path: str = ""
    rows_scanned: int = 0
    valid_rows: int = 0
    malformed_rows: int = 0
    # Rows with a valid chromosome/position but no variant ID: not malformed, but unusable for ID lookups (and,
    # as before, excluded from coordinate lookups). None means unknown (legacy index built before this count).
    skipped_no_variant_id_rows: int | None = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "provider_type": self.provider_type,
            "source_path": self.source_path,
            "rows_scanned": self.rows_scanned,
            "valid_rows": self.valid_rows,
            "malformed_rows": self.malformed_rows,
            "skipped_no_variant_id_rows": self.skipped_no_variant_id_rows,
            "requested_ids_found": len(self.id_coordinates),
            "requested_coordinates_found": len(self.coordinates_found),
        }


class ReferenceProvider(Protocol):
    """Bounded interface used by coordinate inference."""

    provider_type: str
    path: Path

    def lookup(
        self,
        variant_ids: set[str],
        coordinates: set[Coordinate],
    ) -> ReferenceLookupResult:
        """Resolve requested IDs and coordinates in one provider operation."""

    def close(self) -> None:
        """Release provider resources."""

    def __enter__(self) -> "ReferenceProvider":
        """Enter a provider context."""

    def __exit__(self, exc_type, exc, tb) -> None:
        """Exit a provider context."""


def detect_reference_format(path: str | Path) -> str:
    """Detect SQLite or supported raw table format using file signatures."""

    reference = Path(path)
    if not reference.exists():
        raise ReferenceError(f"Reference file not found: {reference}")
    if not reference.is_file():
        raise ReferenceError(f"Reference path is not a regular file: {reference}")
    try:
        if reference.stat().st_size == 0:
            raise ReferenceError(f"Reference file is empty: {reference}")
        with reference.open("rb") as handle:
            prefix = handle.read(len(SQLITE_SIGNATURE))
    except PermissionError as exc:
        raise ReferenceError(f"Reference file is unreadable: {reference}") from exc
    except OSError as exc:
        raise ReferenceError(f"Could not inspect reference file {reference}: {exc}") from exc

    name = reference.name.lower()
    if prefix.startswith(POSITION_INDEX_SIGNATURE):
        return "position_index"
    if prefix == SQLITE_SIGNATURE:
        return "sqlite"
    if name.endswith(SQLITE_SUFFIXES):
        raise ReferenceError(
            f"Invalid SQLite reference (missing SQLite signature): {reference}"
        )
    if prefix.startswith(GZIP_SIGNATURE):
        if name.endswith(RAW_GZIP_SUFFIXES):
            return "raw_table"
        raise ReferenceError(
            "Unsupported compressed reference format. Expected .tsv.gz, "
            f".txt.gz, or .bgz: {reference}"
        )
    if name.endswith((".gz", ".bgz")):
        raise ReferenceError(
            f"Invalid or corrupt gzip reference (missing gzip signature): {reference}"
        )
    if name.endswith(RAW_TEXT_SUFFIXES):
        if b"\x00" in prefix:
            raise ReferenceError(f"Reference is not a readable text table: {reference}")
        return "raw_table"
    raise ReferenceError(
        "Unsupported reference format. Expected .tsv, .txt, .tsv.gz, "
        f".txt.gz, .bgz, or a supported SQLite database: {reference}"
    )


def open_reference(path: str | Path) -> ReferenceProvider:
    """Resolve a validated provider from the actual local file format."""

    reference_format = detect_reference_format(path)
    if reference_format == "position_index":
        from gwas_build_agent.reference.position_index import PositionIndexProvider

        return PositionIndexProvider(path)
    if reference_format == "sqlite":
        from gwas_build_agent.reference.sqlite_reference import (
            SQLiteReferenceProvider,
        )

        return SQLiteReferenceProvider(path)

    from gwas_build_agent.reference.table_reference import TabularReferenceProvider

    return TabularReferenceProvider(path)
