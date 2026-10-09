"""SYNTHETIC post-GWAS reference assets for synthetic validation runs only.

SYNTHETIC VALIDATION DATA — NOT REAL BIOLOGICAL DATA. None of these files describes real genotypes,
genes or variant consequences:

* a synthetic PLINK LD panel (BED/BIM/FAM) with deterministic, distance-decaying LD inside the
  synthetic signal windows and independent genotypes elsewhere;
* a synthetic gene-interval table (gene symbols ``SYNGENE###``);
* precomputed VEP-format annotation JSON (VEP was not executed) whose only consequences are
  synthetic intron/intergenic labels derived from the synthetic gene intervals.

They exist so the real post-GWAS adapter, the real ``gwas-postgwas`` CLI and real PLINK 1.9 can execute
end to end on synthetic data. Every file is checksummed and declared synthetic in its identity.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any

from .generator import Site

PANEL_INDIVIDUALS = 500
LD_DECAY = 6.0
GENE_HALF_WIDTH = 60_000
BACKGROUND_GENE_EVERY = 400


def synthetic_genes(sites: list[Site]) -> list[dict[str, Any]]:
    """One synthetic gene per signal window (around its middle site) plus sparse background genes."""
    ordered = sorted(sites, key=lambda s: (int(s.chr), s.pos))
    genes: list[dict[str, Any]] = []
    windows: dict[str, list[Site]] = {}
    for site in ordered:
        if site.region.startswith("signal_"):
            windows.setdefault(site.region, []).append(site)
    for region in sorted(windows):
        centre = windows[region][len(windows[region]) // 2]
        genes.append({"chromosome": centre.chr, "start": max(centre.pos - GENE_HALF_WIDTH, 1),
                      "end": centre.pos + GENE_HALF_WIDTH})
    background = [s for s in ordered if s.region == "background"]
    for site in background[::BACKGROUND_GENE_EVERY]:
        genes.append({"chromosome": site.chr, "start": max(site.pos - 20_000, 1), "end": site.pos + 20_000})
    genes.sort(key=lambda g: (int(g["chromosome"]), g["start"]))
    for index, gene in enumerate(genes, 1):
        gene["gene_id"] = f"SYNG{index:06d}"
        gene["gene_symbol"] = f"SYNGENE{index:03d}"
    return genes


def write_gene_reference(path: Path, genes: list[dict[str, Any]]) -> None:
    lines = ["gene_id\tgene_symbol\tchromosome\tstart\tend"]
    lines += [f"{g['gene_id']}\t{g['gene_symbol']}\t{g['chromosome']}\t{g['start']}\t{g['end']}" for g in genes]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def synthetic_vep(sites: list[Site], genes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_chr: dict[str, list[dict[str, Any]]] = {}
    for gene in genes:
        by_chr.setdefault(gene["chromosome"], []).append(gene)
    records = []
    for site in sorted(sites, key=lambda s: (int(s.chr), s.pos)):
        overlapping = [g for g in by_chr.get(site.chr, []) if g["start"] <= site.pos <= g["end"]]
        records.append({
            "id": site.rsid, "assembly_name": "GRCh37", "seq_region_name": site.chr,
            "start": site.pos, "end": site.pos, "allele_string": f"{site.ref}/{site.alt}",
            "most_severe_consequence": "intron_variant" if overlapping else "intergenic_variant",
            "transcript_consequences": [
                {"gene_id": g["gene_id"], "gene_symbol": g["gene_symbol"],
                 "consequence_terms": ["intron_variant"], "impact": "MODIFIER"}
                for g in overlapping
            ],
            "synthetic": True,
        })
    return records


def write_vep_json(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps(records, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


def _haplotypes(sites: list[Site], seed: int) -> list[list[int]]:
    """Return per-site ALT-allele haplotypes (2 per individual) with LD only inside signal windows."""
    rng = random.Random(seed)
    n_haplotypes = 2 * PANEL_INDIVIDUALS
    ordered = sorted(sites, key=lambda s: (int(s.chr), s.pos))
    windows: dict[str, list[int]] = {}
    for index, site in enumerate(ordered):
        if site.region.startswith("signal_"):
            windows.setdefault(site.region, []).append(index)
    lead_haplotype: dict[str, list[int]] = {
        region: [1 if rng.random() < 0.3 else 0 for _ in range(n_haplotypes)] for region in sorted(windows)
    }
    position_in_window = {index: (region, members.index(index) - len(members) // 2)
                          for region, members in windows.items() for index in members}
    result = []
    for index, _site in enumerate(ordered):
        frequency = rng.uniform(0.05, 0.5)
        if index in position_in_window:
            region, distance = position_in_window[index]
            copy = math.exp(-abs(distance) / LD_DECAY)
            lead = lead_haplotype[region]
            result.append([lead[h] if rng.random() < copy else int(rng.random() < frequency)
                           for h in range(n_haplotypes)])
        else:
            result.append([int(rng.random() < frequency) for _ in range(n_haplotypes)])
    return result


def write_plink_panel(prefix: Path, sites: list[Site], seed: int) -> None:
    """Write SNP-major PLINK 1 binary files; A1 = ALT, A2 = REF (synthetic genotypes)."""
    ordered = sorted(sites, key=lambda s: (int(s.chr), s.pos))
    haplotypes = _haplotypes(sites, seed)
    with Path(f"{prefix}.fam").open("w", encoding="utf-8") as fam:
        for i in range(1, PANEL_INDIVIDUALS + 1):
            fam.write(f"SYN{i:04d} SYN{i:04d} 0 0 0 -9\n")
    with Path(f"{prefix}.bim").open("w", encoding="utf-8") as bim:
        for site in ordered:
            bim.write(f"{site.chr}\t{site.rsid}\t0\t{site.pos}\t{site.alt}\t{site.ref}\n")
    code = {2: 0b00, 1: 0b10, 0: 0b11}  # count of A1 (ALT) alleles -> PLINK 2-bit code
    with Path(f"{prefix}.bed").open("wb") as bed:
        bed.write(bytes([0x6C, 0x1B, 0x01]))
        for alleles in haplotypes:
            dosages = [alleles[2 * i] + alleles[2 * i + 1] for i in range(PANEL_INDIVIDUALS)]
            packed = bytearray()
            for start in range(0, PANEL_INDIVIDUALS, 4):
                byte = 0
                for offset, dosage in enumerate(dosages[start:start + 4]):
                    byte |= code[dosage] << (2 * offset)
                packed.append(byte)
            bed.write(bytes(packed))
