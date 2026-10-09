from __future__ import annotations

import csv
import gzip
import io
from pathlib import Path

import pandas as pd


def _detect_delimiter(sample: str) -> str:
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t; ")
        return dialect.delimiter
    except csv.Error:
        if "\t" in sample:
            return "\t"
        if "," in sample:
            return ","
        return "\t"


def _read_sample(path: str | Path) -> str:
    input_path = Path(path)
    if input_path.suffix == ".gz":
        import gzip

        with gzip.open(input_path, "rt", encoding="utf-8", newline="") as handle:
            return handle.read(4096)
    return input_path.read_text(encoding="utf-8")[:4096]


def read_table(path: str | Path, delimiter: str | None = None) -> tuple[list[str], pd.DataFrame]:
    sample = _read_sample(path)
    use_delimiter = delimiter or _detect_delimiter(sample)
    frame = pd.read_csv(
        path,
        sep=use_delimiter,
        dtype=str,
        keep_default_na=False,
        na_filter=False,
        engine="python",
    )
    if frame.columns.empty:
        raise ValueError(f"Could not detect a header row in '{path}'.")
    return list(frame.columns), frame


def write_gzip_tsv(path: str | Path, frame: pd.DataFrame, **to_csv_kwargs) -> None:
    """Write a gzip TSV whose bytes depend only on its content.

    The gzip header carries no modification time (mtime=0) and no embedded file name, so identical tables written
    by different runs (different timestamps and run-specific file names) have identical bytes and SHA256.
    """
    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed, \
            io.TextIOWrapper(compressed, encoding="utf-8", newline="") as handle:
        frame.to_csv(handle, sep="\t", index=False, lineterminator="\n", **to_csv_kwargs)


def write_table(path: str | Path, frame: pd.DataFrame, fieldnames: list[str]) -> None:
    ordered = frame.reindex(columns=fieldnames)
    if str(path).endswith(".gz"):
        write_gzip_tsv(path, ordered, na_rep="NA")
        return
    ordered.to_csv(path, sep="\t", index=False, na_rep="NA")


def describe_input(path: str | Path) -> tuple[bool, int | None]:
    input_path = Path(path)
    if not input_path.exists():
        return False, None
    return True, input_path.stat().st_size
