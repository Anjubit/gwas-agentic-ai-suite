from __future__ import annotations

import bz2
import gzip
import io
import lzma
from pathlib import Path


def open_text(path: str | Path):
    p = Path(path)
    name = p.name.lower()
    if name.endswith((".gz", ".bgz")):
        return gzip.open(p, "rt", encoding="utf-8", errors="replace", newline="")
    if name.endswith(".bz2"):
        return bz2.open(p, "rt", encoding="utf-8", errors="replace", newline="")
    if name.endswith(".xz"):
        return lzma.open(p, "rt", encoding="utf-8", errors="replace", newline="")
    return p.open("rt", encoding="utf-8", errors="replace", newline="")


def strip_compression_suffix(name: str) -> str:
    for suffix in (".gz", ".bgz", ".bz2", ".xz"):
        if name.lower().endswith(suffix):
            return name[: -len(suffix)]
    return name
