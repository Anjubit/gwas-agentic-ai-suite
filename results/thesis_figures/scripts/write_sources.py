"""Merge the per-script source records into SOURCES.csv (item, value, file path, field/line)."""
from __future__ import annotations

import csv

from common import ROOT, all_sources

src = all_sources()
with open(ROOT / "SOURCES.csv", "w", newline="", encoding="utf8") as fh:
    w = csv.writer(fh)
    w.writerow(["item", "value", "file path", "field/line"])
    for k in sorted(src):
        r = src[k]
        w.writerow([r["item"], r["value"], r["file"], r["field"]])
print(f"SOURCES.csv: {len(src)} items")
