"""Compact, memory-mapped position index for large variant-coordinate reference tables.

Built once from a raw reference table, the index answers ``lookup`` with binary searches over
memory-mapped arrays instead of streaming the table. Results are identical to
``TabularReferenceProvider`` on the same table: the same rows are parsed, normalised and counted.

File layout: ``MAGIC`` (8 bytes), header length (uint64 little-endian), UTF-8 JSON header, then
64-byte aligned arrays described in the header:

- ``ids``: sorted rs numbers (``rsN`` -> N) of valid rows; ``id_coords``: their packed coordinates;
- ``coords``: sorted unique packed coordinates of all valid rows.

A packed coordinate is ``chromosome_code << 32 | position``. Valid identifiers that are not
``rsN`` are kept verbatim in the header (``other_ids``).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from array import array
from pathlib import Path

from gwas_build_agent.exceptions import ReferenceError
from gwas_build_agent.reference.provider import Coordinate, ReferenceLookupResult, normalize_variant_id

MAGIC = b"GBAIDX1\n"
FORMAT = "gwas-build-agent-position-index"
VERSION = 1
_ALIGN = 64
_MAX_OTHER_IDS = 1_000_000
_RS = re.compile(r"^rs(\d{1,19})$")
_CHROM_CODES = {**{str(i): i for i in range(1, 23)}, "X": 23, "Y": 24, "XY": 25, "MT": 26}
_CODE_CHROMS = {code: chrom for chrom, code in _CHROM_CODES.items()}


def _pack(chrom: str, pos: int) -> int | None:
    code = _CHROM_CODES.get(chrom)
    if code is None or not 0 < pos < 2**32:
        return None
    return (code << 32) | pos


def _unpack(value: int) -> Coordinate:
    return _CODE_CHROMS[int(value) >> 32], int(value) & 0xFFFFFFFF


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_position_index(source: str | Path, output: str | Path, *, overwrite: bool = False) -> dict[str, object]:
    """Build an index from a raw reference table (one pass, then sort)."""
    import numpy as np

    from gwas_build_agent.reference.table_reference import TabularReferenceProvider

    source, output = Path(source), Path(output)
    if output.exists() and not overwrite:
        raise ReferenceError(f"Index already exists: {output}")
    started = time.perf_counter()
    reader = TabularReferenceProvider(source)
    ids, id_coords, coords = array("Q"), array("Q"), array("Q")
    other_ids: dict[str, list[list[object]]] = {}
    rows_scanned = valid_rows = malformed_rows = skipped_no_variant_id_rows = 0
    with reader._open() as handle:
        layout = reader._read_layout(handle)
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            rows_scanned += 1
            status, parsed = reader._classify_row(line, layout)
            if status == "no_variant_id":
                skipped_no_variant_id_rows += 1
                continue
            if parsed is None:
                malformed_rows += 1
                continue
            variant_id, chrom, pos = parsed
            packed = _pack(chrom, pos)
            if packed is None:
                raise ReferenceError(f"Coordinate cannot be indexed: {chrom}:{pos}")
            valid_rows += 1
            coords.append(packed)
            match = _RS.match(variant_id)
            if match and int(match.group(1)) < 2**63:
                ids.append(int(match.group(1)))
                id_coords.append(packed)
            else:
                other_ids.setdefault(variant_id, []).append([chrom, pos])
                if len(other_ids) > _MAX_OTHER_IDS:
                    raise ReferenceError("Too many non-rsID identifiers for a position index")
    if valid_rows == 0:
        raise ReferenceError(f"Reference table contains no valid variant rows: {source}")

    ids_np = np.frombuffer(ids, dtype=np.uint64)
    order = np.argsort(ids_np, kind="stable")
    id_dtype = np.uint32 if (ids_np.size == 0 or int(ids_np.max()) < 2**32) else np.uint64
    arrays = {
        "ids": ids_np[order].astype(id_dtype),
        "id_coords": np.frombuffer(id_coords, dtype=np.uint64)[order],
        "coords": np.unique(np.frombuffer(coords, dtype=np.uint64)),
    }
    del ids, id_coords, coords, order

    header: dict[str, object] = {
        "format": FORMAT,
        "version": VERSION,
        "source": {"path": str(source.resolve()), "sha256": _sha256(source), "size_bytes": source.stat().st_size},
        "counts": {"rows_scanned": rows_scanned, "valid_rows": valid_rows, "malformed_rows": malformed_rows,
                   "skipped_no_variant_id_rows": skipped_no_variant_id_rows},
        "other_ids": other_ids,
        "arrays": {},
    }
    # Offsets depend on the header length, which depends on the offsets: settle iteratively.
    for _ in range(5):
        encoded = json.dumps(header, sort_keys=True).encode("utf-8")
        offset = _aligned(len(MAGIC) + 8 + len(encoded))
        layout_info = {}
        for name, values in arrays.items():
            layout_info[name] = {"dtype": values.dtype.str, "offset": offset, "length": int(values.size)}
            offset = _aligned(offset + values.nbytes)
        if header["arrays"] == layout_info:
            break
        header["arrays"] = layout_info
    encoded = json.dumps(header, sort_keys=True).encode("utf-8")
    temporary = output.with_name(output.name + ".tmp")
    with temporary.open("wb") as handle:
        handle.write(MAGIC)
        handle.write(len(encoded).to_bytes(8, "little"))
        handle.write(encoded)
        for name, values in arrays.items():
            handle.write(b"\x00" * (header["arrays"][name]["offset"] - handle.tell()))
            handle.write(values.tobytes())
        handle.write(b"\x00" * (_aligned(handle.tell()) - handle.tell()))
    temporary.replace(output)
    return {
        "index": str(output),
        "sha256": _sha256(output),
        "size_bytes": output.stat().st_size,
        "source_sha256": header["source"]["sha256"],
        "counts": header["counts"],
        "rs_ids": int(arrays["ids"].size),
        "other_ids": len(other_ids),
        "unique_coordinates": int(arrays["coords"].size),
        "build_seconds": round(time.perf_counter() - started, 3),
    }


def _aligned(value: int) -> int:
    return (value + _ALIGN - 1) // _ALIGN * _ALIGN


def read_header(path: str | Path) -> dict[str, object]:
    path = Path(path)
    try:
        with path.open("rb") as handle:
            if handle.read(len(MAGIC)) != MAGIC:
                raise ReferenceError(f"Not a position index: {path}")
            length = int.from_bytes(handle.read(8), "little")
            header = json.loads(handle.read(length).decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise ReferenceError(f"Invalid position index {path}: {exc}") from exc
    if header.get("format") != FORMAT or header.get("version") != VERSION:
        raise ReferenceError(f"Unsupported position index format: {path}")
    size = path.stat().st_size
    for name, spec in header["arrays"].items():
        end = spec["offset"] + spec["length"] * int(spec["dtype"][-1])
        if end > size:
            raise ReferenceError(f"Truncated position index {path}: array {name!r} exceeds file size")
    return header


class PositionIndexProvider:
    """Binary-search lookups over a memory-mapped position index."""

    provider_type = "position_index"

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.header = read_header(self.path)
        self._arrays = None

    def __enter__(self) -> "PositionIndexProvider":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        self._arrays = None

    def _load(self):
        if self._arrays is None:
            import numpy as np

            self._arrays = {
                name: np.memmap(self.path, dtype=np.dtype(spec["dtype"]), mode="r", offset=spec["offset"], shape=(spec["length"],))
                for name, spec in self.header["arrays"].items()
            }
        return self._arrays

    def lookup(self, variant_ids: set[str], coordinates: set[Coordinate]) -> ReferenceLookupResult:
        import numpy as np

        counts = self.header["counts"]
        result = ReferenceLookupResult(
            provider_type=self.provider_type,
            source_path=str(self.path),
            rows_scanned=counts["rows_scanned"],
            valid_rows=counts["valid_rows"],
            malformed_rows=counts["malformed_rows"],
            # Indexes built before this count existed lumped ID-less rows into malformed_rows: unknown (None).
            skipped_no_variant_id_rows=counts.get("skipped_no_variant_id_rows"),
        )
        requested = {normalize_variant_id(v) for v in variant_ids if normalize_variant_id(v)}
        if not requested and not coordinates:
            return result
        arrays = self._load()
        ids, id_coords, coords = arrays["ids"], arrays["id_coords"], arrays["coords"]
        other_ids = self.header["other_ids"]
        for variant_id in requested:
            match = _RS.match(variant_id)
            if match:
                number = int(match.group(1))
                if number >= np.iinfo(ids.dtype).max:
                    continue
                key = ids.dtype.type(number)
                left, right = np.searchsorted(ids, key, "left"), np.searchsorted(ids, key, "right")
                if right > left:
                    result.id_coordinates[variant_id] = {_unpack(value) for value in id_coords[left:right]}
            elif variant_id in other_ids:
                result.id_coordinates[variant_id] = {(str(c), int(p)) for c, p in other_ids[variant_id]}
        for chrom, pos in coordinates:
            packed = _pack(chrom, pos)
            if packed is None:
                continue
            at = np.searchsorted(coords, np.uint64(packed))
            if at < coords.size and int(coords[at]) == packed:
                result.coordinates_found.add((chrom, pos))
        return result
