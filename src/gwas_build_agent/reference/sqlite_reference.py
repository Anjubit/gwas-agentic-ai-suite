from __future__ import annotations

import csv
import re
import sqlite3
from pathlib import Path

from gwas_build_agent.exceptions import ReferenceError
from gwas_build_agent.reference.provider import (
    Coordinate,
    ReferenceLookupResult,
    SQLITE_SIGNATURE,
    normalize_chrom,
    normalize_variant_id,
)
from gwas_build_agent.tools.io_utils import open_text


class SQLiteReference:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            raise ReferenceError(f"Reference file not found: {self.path}")
        try:
            with self.path.open("rb") as handle:
                signature = handle.read(len(SQLITE_SIGNATURE))
        except PermissionError as exc:
            raise ReferenceError(f"SQLite reference is unreadable: {self.path}") from exc
        except OSError as exc:
            raise ReferenceError(
                f"Could not inspect SQLite reference {self.path}: {exc}"
            ) from exc
        if signature != SQLITE_SIGNATURE:
            raise ReferenceError(
                f"Invalid SQLite reference (missing SQLite signature): {self.path}"
            )

        try:
            self.conn = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
            self.conn.row_factory = sqlite3.Row
            columns = {
                row["name"]
                for row in self.conn.execute("PRAGMA table_info(variants)")
            }
            required = {"variant_id", "chromosome", "position"}
            if not required.issubset(columns):
                raise ReferenceError(
                    "SQLite reference is missing the variants table or required "
                    f"columns {sorted(required)}: {self.path}"
                )
            if self.conn.execute("SELECT 1 FROM variants LIMIT 1").fetchone() is None:
                raise ReferenceError(f"SQLite reference contains no variants: {self.path}")
        except ReferenceError:
            if hasattr(self, "conn"):
                self.conn.close()
            raise
        except sqlite3.DatabaseError as exc:
            if hasattr(self, "conn"):
                self.conn.close()
            raise ReferenceError(
                f"Invalid SQLite reference database {self.path}: {exc}"
            ) from exc

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def get_many_ids(self, ids: list[str]) -> dict[str, tuple[str, int]]:
        out: dict[str, tuple[str, int]] = {}
        clean = [normalize_variant_id(x) for x in ids if normalize_variant_id(x)]
        for start in range(0, len(clean), 800):
            chunk = clean[start:start + 800]
            placeholders = ",".join("?" for _ in chunk)
            sql = f"SELECT variant_id, chromosome, position FROM variants WHERE variant_id IN ({placeholders})"
            for row in self.conn.execute(sql, chunk):
                variant_id = normalize_variant_id(row["variant_id"])
                chromosome = normalize_chrom(row["chromosome"])
                if chromosome is not None:
                    out[variant_id] = (chromosome, int(row["position"]))
        return out

    def contains_coordinate(self, chrom: str, pos: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM variants WHERE chromosome=? AND position=? LIMIT 1", (chrom, pos)
        ).fetchone()
        return row is not None

    def get_many_coordinates(
        self,
        coordinates: set[Coordinate],
    ) -> set[Coordinate]:
        found: set[Coordinate] = set()
        values = sorted(coordinates)
        for start in range(0, len(values), 400):
            chunk = values[start:start + 400]
            if not chunk:
                continue
            predicates = " OR ".join(
                "(chromosome=? AND position=?)" for _ in chunk
            )
            parameters = [
                value
                for chromosome, position in chunk
                for value in (chromosome, position)
            ]
            sql = (
                "SELECT chromosome, position FROM variants WHERE "
                f"{predicates}"
            )
            for row in self.conn.execute(sql, parameters):
                chromosome = normalize_chrom(row["chromosome"])
                if chromosome is not None:
                    found.add((chromosome, int(row["position"])))
        return found


class SQLiteReferenceProvider:
    """Provider adapter for existing prebuilt SQLite references."""

    provider_type = "sqlite"

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.reference = SQLiteReference(path)

    def __enter__(self) -> "SQLiteReferenceProvider":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        self.reference.close()

    def lookup(
        self,
        variant_ids: set[str],
        coordinates: set[Coordinate],
    ) -> ReferenceLookupResult:
        try:
            id_hits = self.reference.get_many_ids(sorted(variant_ids))
            coordinate_hits = self.reference.get_many_coordinates(coordinates)
        except sqlite3.DatabaseError as exc:
            raise ReferenceError(
                f"Could not query SQLite reference {self.path}: {exc}"
            ) from exc
        return ReferenceLookupResult(
            id_coordinates={
                variant_id: {coordinate}
                for variant_id, coordinate in id_hits.items()
            },
            coordinates_found=coordinate_hits,
            provider_type=self.provider_type,
            source_path=str(self.path),
            valid_rows=len(id_hits),
        )


def _normalize_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def build_sqlite_reference(
    input_path: str | Path,
    output_path: str | Path,
    *,
    variant_col: str | None = None,
    chromosome_col: str | None = None,
    position_col: str | None = None,
    overwrite: bool = False,
) -> dict[str, int]:
    """Build an indexed reference DB from a TSV/CSV/whitespace table.

    The reference should contain one row per reference variant and columns equivalent to
    variant_id/rsid, chromosome/chr, and position/bp.
    """
    source = Path(input_path)
    output = Path(output_path)
    if output.exists() and not overwrite:
        raise FileExistsError(f"Reference DB exists: {output}")
    if output.exists():
        output.unlink()
    output.parent.mkdir(parents=True, exist_ok=True)

    aliases = {
        "variant": ("rsid", "rs_id", "variant_id", "snp", "id", "snpid"),
        "chromosome": ("chromosome", "chr", "chrom", "chromosome_name"),
        "position": (
            "position",
            "pos",
            "bp",
            "base_pair_location",
            "base_pair_position",
        ),
    }

    with open_text(source) as handle:
        header = None
        for line in handle:
            if not line.strip() or line.startswith("##"):
                continue
            header = line.lstrip("#").rstrip("\n\r")
            break
        if header is None:
            raise ValueError("Reference file has no header")
        delimiter = "\t" if "\t" in header else "," if "," in header else None
        fields = next(csv.reader([header], delimiter=delimiter)) if delimiter else re.split(r"\s+", header.strip())
        norm_map = {_normalize_header(x): x for x in fields}

        def choose(explicit: str | None, key: str) -> str:
            if explicit:
                if explicit not in fields:
                    raise ValueError(f"Column not found: {explicit}")
                return explicit
            for alias in aliases[key]:
                if alias in norm_map:
                    return norm_map[alias]
            raise ValueError(f"Could not identify {key} column in reference")

        vcol = choose(variant_col, "variant")
        ccol = choose(chromosome_col, "chromosome")
        pcol = choose(position_col, "position")

        conn = sqlite3.connect(output)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("CREATE TABLE variants (variant_id TEXT PRIMARY KEY, chromosome TEXT NOT NULL, position INTEGER NOT NULL)")
            conn.execute("CREATE INDEX idx_coord ON variants(chromosome, position)")
            inserted = skipped = 0
            batch: list[tuple[str, str, int]] = []
            for line in handle:
                if not line.strip() or line.startswith("#"):
                    continue
                row = next(csv.reader([line.rstrip("\n\r")], delimiter=delimiter)) if delimiter else re.split(r"\s+", line.strip())
                if len(row) != len(fields):
                    skipped += 1
                    continue
                record = dict(zip(fields, row))
                vid = normalize_variant_id(record[vcol])
                chrom = normalize_chrom(record[ccol])
                try:
                    pos = int(float(record[pcol]))
                except Exception:
                    pos = 0
                if not vid or chrom is None or pos <= 0:
                    skipped += 1
                    continue
                batch.append((vid, chrom, pos))
                if len(batch) >= 10000:
                    conn.executemany("INSERT OR REPLACE INTO variants VALUES (?, ?, ?)", batch)
                    inserted += len(batch)
                    batch.clear()
            if batch:
                conn.executemany("INSERT OR REPLACE INTO variants VALUES (?, ?, ?)", batch)
                inserted += len(batch)
            conn.commit()
        finally:
            conn.close()
    return {"inserted": inserted, "skipped": skipped}
