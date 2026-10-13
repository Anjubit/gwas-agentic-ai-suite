# ----------------------------------------------------------------------------
# What:    Select real GRCh37 reference sites for the synthetic validation data (harmoniser environment).
# Inputs:  --grch37-table, --grch38-table, --fasta, --dbsnp, --out
# Outputs: selected-site table at --out
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Select real GRCh37 reference sites for SYNTHETIC validation data (read-only, deterministic).

Run with the harmoniser environment (pysam):

    <gwas-harmonization-main>/.venv/bin/python scripts/synthetic_validation/select_reference_sites.py \
        --grch37-table .../grch37_1kg_dbsnp151.txt.gz --grch38-table .../grch38_1kg_dbsnp151.txt.gz \
        --fasta .../human_g1k_v37.fasta --dbsnp .../GCF_000001405.25.gz --out sites.tsv

Sites are chosen by fixed stride (no randomness) from the build-agent's 1000 Genomes / dbSNP 151 GRCh37
table, restricted to autosomal biallelic SNVs, and kept only when ALL of these reference checks agree:

* the GRCh37 FASTA base at the position equals the table's non-effect (reference) allele;
* the harmoniser's dbSNP (build 157, GRCh37) VCF has a record at that position with the same REF, the
  table's alternate allele among its ALTs, and the same rsID (so expected rsID behaviour is reference-backed);
The rsID's unique GRCh38 position in the build-agent's GRCh38 table is recorded when it exists (the
expected liftover target); sites without one keep grch38_pos=NA and carry no liftover expectation.

Only reference facts are written; no synthetic statistics and no expected harmoniser output.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import pysam

STRIDE = 7800
SIGNAL_WINDOWS = [  # (chromosome, start, window length, stride in SNV lines, max sites)
    ("3", 50_000_000, 400_000, 4, 40),
    ("8", 120_000_000, 400_000, 4, 40),
    ("11", 70_000_000, 400_000, 4, 40),
    ("15", 60_000_000, 400_000, 4, 40),
    ("19", 45_000_000, 400_000, 4, 40),
]
AUTOSOMES = {str(i) for i in range(1, 23)}
BASES = set("ACGT")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 22), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stream_candidates(table: Path):
    """Yield (region, chr, pos, rsid, ref, alt) by fixed stride plus dense signal windows."""
    window_counts = {index: 0 for index in range(len(SIGNAL_WINDOWS))}
    window_seen = {index: 0 for index in range(len(SIGNAL_WINDOWS))}
    previous = None
    pending = None
    line_number = 0
    with gzip.open(table, "rt", encoding="utf-8") as handle:
        next(handle)
        for line in handle:
            line_number += 1
            _, rsid, chrom, pos, ref, alt = line.rstrip("\n").split("\t")
            key = (chrom, pos)
            # A position repeated on consecutive lines is multiallelic: discard every record there.
            if pending is not None:
                if pending[1] == chrom and pending[2] == int(pos):
                    pending = None
                    previous = key
                    continue
                yield pending
                pending = None
            if key == previous:
                previous = key
                continue
            previous = key
            if chrom not in AUTOSOMES or ref not in BASES or alt not in BASES or ref == alt or not rsid.startswith("rs"):
                continue
            region = None
            for index, (w_chr, start, length, stride, limit) in enumerate(SIGNAL_WINDOWS):
                if chrom == w_chr and start <= int(pos) < start + length and window_counts[index] < limit:
                    window_seen[index] += 1
                    if window_seen[index] % stride == 0:
                        window_counts[index] += 1
                        region = f"signal_{index + 1}"
            if region is None and line_number % STRIDE == 0:
                region = "background"
            if region is not None:
                pending = (region, chrom, int(pos), rsid, ref, alt)
    if pending is not None:
        yield pending


def grch38_positions(table: Path, rsids: set[str]) -> dict[str, tuple[str, int]]:
    found: dict[str, tuple[str, int] | None] = {}
    with gzip.open(table, "rt", encoding="utf-8") as handle:
        next(handle)
        for line in handle:
            fields = line.split("\t", 4)
            rsid = fields[1]
            if rsid in rsids:
                value = (fields[2], int(fields[3]))
                found[rsid] = None if rsid in found and found[rsid] != value else value
    return {key: value for key, value in found.items() if value is not None}


def main() -> None:
    parser = argparse.ArgumentParser()
    for name in ("--grch37-table", "--grch38-table", "--fasta", "--dbsnp", "--out"):
        parser.add_argument(name, required=True, type=Path)
    args = parser.parse_args()

    fasta = pysam.FastaFile(str(args.fasta))
    dbsnp = pysam.VariantFile(str(args.dbsnp))
    contig = {}
    for name in dbsnp.header.contigs:
        if name.startswith("NC_0000"):
            number = str(int(name.split(".")[0][len("NC_0000"):]))
            if number in AUTOSOMES:
                contig[number] = name

    selected = []
    rejected = {"fasta_ref_mismatch": 0, "dbsnp_absent_or_disagrees": 0}
    for region, chrom, pos, rsid, ref, alt in stream_candidates(args.grch37_table):
        if fasta.fetch(chrom, pos - 1, pos).upper() != ref:
            rejected["fasta_ref_mismatch"] += 1
            continue
        records = [rec for rec in dbsnp.fetch(contig[chrom], pos - 1, pos) if rec.pos == pos]
        if not any(rec.ref == ref and rec.alts and alt in rec.alts and rec.id == rsid for rec in records):
            rejected["dbsnp_absent_or_disagrees"] += 1
            continue
        selected.append({"region": region, "chr": chrom, "pos": pos, "rsid": rsid, "ref": ref, "alt": alt,
                         "dbsnp_alt_count": max(len(rec.alts or ()) for rec in records if rec.id == rsid)})

    lifted = grch38_positions(args.grch38_table, {row["rsid"] for row in selected})
    rows = []
    without_grch38 = 0
    for row in selected:
        if row["rsid"] in lifted:
            row["grch38_chr"], row["grch38_pos"] = lifted[row["rsid"]]
        else:
            row["grch38_chr"], row["grch38_pos"] = "NA", "NA"
            without_grch38 += 1
        rows.append(row)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    columns = ["region", "chr", "pos", "rsid", "ref", "alt", "dbsnp_alt_count", "grch38_chr", "grch38_pos"]
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    manifest = {
        "schema_version": "synthetic_reference_sites.v1",
        "label": "SYNTHETIC VALIDATION DATA — NOT REAL BIOLOGICAL DATA (real reference sites only)",
        "selection": {"stride": STRIDE, "signal_windows": SIGNAL_WINDOWS},
        "sources": {name: {"path": str(path), "sha256": sha256(path)} for name, path in (
            ("grch37_table", args.grch37_table), ("grch38_table", args.grch38_table),
            ("fasta", args.fasta), ("dbsnp", args.dbsnp))},
        "selected": len(rows),
        "by_region": {region: sum(1 for r in rows if r["region"] == region) for region in sorted({r["region"] for r in rows})},
        "rejected": rejected,
        "without_unique_grch38_position": without_grch38,
        "sites_sha256": sha256(args.out),
    }
    args.out.with_suffix(".manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("selected", "by_region", "rejected", "without_unique_grch38_position")}, indent=2))


if __name__ == "__main__":
    main()
