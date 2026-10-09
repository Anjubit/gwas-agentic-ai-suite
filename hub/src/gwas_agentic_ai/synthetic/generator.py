"""Deterministic SYNTHETIC GWAS summary-statistics generator with an evaluation-only truth set.

SYNTHETIC VALIDATION DATA — NOT REAL BIOLOGICAL DATA.

Variants are placed on real GRCh37 reference sites (selected by `scripts/synthetic_validation/
select_reference_sites.py`, which verified each site against the GRCh37 FASTA and the harmoniser's dbSNP
build 157 VCF). Effect sizes, standard errors, allele frequencies and p-values are synthetic and drawn
from a fixed-seed generator.

The truth set states, for every deliberately planted row, the expected harmoniser outcome derived from
(a) the documented transformation semantics (docs/HARMONISATION_TRANSFORMATIONS.md, the harmoniser's
palindrome/duplicate/dbSNP policies) and (b) the reference facts of the site (REF/ALT, rsID, GRCh38
position). It is never derived from harmoniser output, and it is never given to the harmoniser or to the
Supervisor: it is written to a separate evaluation-only location.
"""

from __future__ import annotations

import csv
import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SYNTHETIC_LABEL = "SYNTHETIC VALIDATION DATA — NOT REAL BIOLOGICAL DATA"
GENERATOR_VERSION = "1.0.0"
COMPLEMENT = {"A": "T", "T": "A", "C": "G", "G": "C"}
PALINDROMIC = {frozenset("AT"), frozenset("CG")}
INPUT_COLUMNS = ["SNP", "CHR", "BP", "A1", "A2", "FREQ", "BETA", "OR", "SE", "P"]
TRUTH_COLUMNS = [
    "source_row_id", "case_id", "category", "input_snp", "input_chromosome", "input_position",
    "input_effect_allele", "input_other_allele", "input_beta", "input_odds_ratio", "input_eaf", "input_se",
    "input_pvalue", "reference_ref", "reference_alt", "reference_rsid", "expected_classification",
    "expected_transformation", "expected_effect_allele", "expected_other_allele", "expected_beta",
    "expected_odds_ratio", "expected_eaf", "expected_pvalue", "expected_disposition",
    "expected_reason_tokens", "expected_review_buckets", "expected_canonical_rsid",
    "expected_rsid_status", "expected_grch38_position", "basis",
]
# Planted validation cases (the rest of the dataset is ordinary synthetic background).
PLANT_COUNTS = {
    "aligned": 25,
    "allele_swap": 25,
    "strand_complement": 15,
    "swap_and_complement": 15,
    "palindromic_at": 10,
    "palindromic_cg": 10,
    "reference_mismatch": 15,
    "duplicate_pair": 5,
    "missing_rsid": 15,
    "missing_se": 5,
    "invalid_pvalue": 3,
    "null_pvalue": 10,
}
EXCLUSION_CASES = frozenset({"missing_se", "invalid_pvalue"})


@dataclass(frozen=True)
class Site:
    region: str
    chr: str
    pos: int
    rsid: str
    ref: str
    alt: str
    dbsnp_alt_count: int
    grch38_pos: int | None


@dataclass(frozen=True)
class SyntheticConfig:
    seed: int = 20261001
    n_cases: int = 20000
    n_controls: int = 30000
    phenotype: str = "synthetic validation trait"
    study_accession: str = "SYNTHETIC-VALIDATION-001"
    lead_z: float = 9.0
    signal_decay: float = 6.0
    # Planted rows that GWASLab's basic_check removes (missing SE, out-of-range p). Synthetic run 001
    # showed the authoritative harmoniser then aborts (GWASLab row-identity check) instead of excluding
    # them row by row; set False to validate the rest of the pipeline. The choice is recorded.
    plant_exclusion_cases: bool = True

    @property
    def neff(self) -> float:
        return 4.0 / (1.0 / self.n_cases + 1.0 / self.n_controls)


@dataclass
class GeneratedDataset:
    rows: list[dict[str, str]]
    truth: list[dict[str, str]]
    summary: dict[str, Any] = field(default_factory=dict)


def load_sites(path: Path) -> list[Site]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return [
            Site(row["region"], row["chr"], int(row["pos"]), row["rsid"], row["ref"], row["alt"],
                 int(row["dbsnp_alt_count"]), None if row["grch38_pos"] == "NA" else int(row["grch38_pos"]))
            for row in csv.DictReader(handle, delimiter="\t")
        ]


def fmt(value: float, digits: int = 6) -> str:
    return f"{value:.{digits}g}"


def pvalue_from(beta: float, se: float) -> float:
    return math.erfc(abs(beta / se) / math.sqrt(2.0))


def palindromic(a: str, b: str) -> bool:
    return frozenset((a, b)) in PALINDROMIC


class _Builder:
    def __init__(self, config: SyntheticConfig) -> None:
        self.config = config
        self.rng = random.Random(config.seed)

    def statistics(self, z: float) -> dict[str, float]:
        """ALT-allele frequency and ALT-oriented effect for a given z (synthetic)."""
        f = round(self.rng.uniform(0.05, 0.95), 4)
        se = float(fmt(1.0 / math.sqrt(2.0 * self.config.neff * f * (1.0 - f))))
        beta = float(fmt(z * se))
        return {"f": f, "se": se, "beta": beta}

    @staticmethod
    def row(snp: str, site: Site, ea: str, oa: str, eaf: float, beta: float, se: float | None,
            p: float | str) -> dict[str, str]:
        return {
            "SNP": snp, "CHR": site.chr, "BP": str(site.pos), "A1": ea, "A2": oa, "FREQ": f"{eaf:.4f}",
            "BETA": fmt(beta), "OR": fmt(math.exp(beta)), "SE": "NA" if se is None else fmt(se),
            "P": p if isinstance(p, str) else fmt(p),
        }


def _truth(row_id: int, case_id: str, category: str, site: Site, row: dict[str, str], **expected: str) -> dict[str, str]:
    record = {column: "NA" for column in TRUTH_COLUMNS}
    record.update(
        source_row_id=f"row-{row_id:012d}", case_id=case_id, category=category, input_snp=row["SNP"],
        input_chromosome=row["CHR"], input_position=row["BP"], input_effect_allele=row["A1"],
        input_other_allele=row["A2"], input_beta=row["BETA"], input_odds_ratio=row["OR"],
        input_eaf=row["FREQ"], input_se=row["SE"], input_pvalue=row["P"], reference_ref=site.ref,
        reference_alt=site.alt, reference_rsid=site.rsid,
        expected_grch38_position=str(site.grch38_pos) if site.grch38_pos is not None else "NA",
    )
    record.update(expected)
    return record


def generate(sites: list[Site], config: SyntheticConfig = SyntheticConfig()) -> GeneratedDataset:
    """Build input rows and the truth set. Pure and deterministic for a given site list and seed."""
    builder = _Builder(config)
    rng = builder.rng
    counts = {k: v for k, v in PLANT_COUNTS.items()
              if config.plant_exclusion_cases or k not in EXCLUSION_CASES}
    ordered = sorted(sites, key=lambda s: (int(s.chr), s.pos))

    # Deterministic assignment of planted cases from eligible background sites.
    eligible = [s for s in ordered if s.region == "background" and s.dbsnp_alt_count == 1 and s.grch38_pos]
    plain = [s for s in eligible if not palindromic(s.ref, s.alt)]
    at_sites = [s for s in eligible if frozenset((s.ref, s.alt)) == frozenset("AT")]
    cg_sites = [s for s in eligible if frozenset((s.ref, s.alt)) == frozenset("CG")]
    plain_pick = rng.sample(plain, sum(v for k, v in counts.items() if k not in {"palindromic_at", "palindromic_cg"}))
    assignment: dict[tuple[str, int], str] = {}
    cursor = 0
    for category, count in counts.items():
        if category == "palindromic_at":
            chosen = rng.sample(at_sites, count)
        elif category == "palindromic_cg":
            chosen = rng.sample(cg_sites, count)
        else:
            chosen, cursor = plain_pick[cursor:cursor + count], cursor + count
        for site in chosen:
            assignment[(site.chr, site.pos)] = category

    # Signal windows: one planted genome-wide-significant lead per window (middle site).
    windows: dict[str, list[Site]] = {}
    for site in ordered:
        if site.region.startswith("signal_"):
            windows.setdefault(site.region, []).append(site)
    signal_z: dict[tuple[str, int], float] = {}
    leads: set[tuple[str, int]] = set()
    for region in sorted(windows):
        members = windows[region]
        lead = len(members) // 2
        sign = 1.0 if rng.random() < 0.5 else -1.0
        leads.add((members[lead].chr, members[lead].pos))
        for index, site in enumerate(members):
            decay = math.exp(-abs(index - lead) / config.signal_decay)
            noise = 0.0 if index == lead else rng.gauss(0.0, 0.7)
            signal_z[(site.chr, site.pos)] = sign * config.lead_z * decay + noise

    rows: list[dict[str, str]] = []
    truth: list[dict[str, str]] = []
    counters: dict[str, int] = {}

    def add(row: dict[str, str]) -> int:
        rows.append(row)
        return len(rows)

    def case(category: str) -> str:
        counters[category] = counters.get(category, 0) + 1
        return f"{category}-{counters[category]:03d}"

    for site in ordered:
        key = (site.chr, site.pos)
        category = assignment.get(key)
        z = signal_z.get(key, rng.gauss(0.0, 1.0))
        if category == "null_pvalue":
            z = rng.uniform(-0.5, 0.5)
        stats = builder.statistics(z)
        f, se, beta = stats["f"], stats["se"], stats["beta"]
        p = pvalue_from(beta, se)
        ref, alt = site.ref, site.alt
        aligned = dict(EA=alt, OA=ref, eaf=f, beta=beta)
        swapped = dict(EA=ref, OA=alt, eaf=round(1.0 - f, 4), beta=-beta)
        aligned_expect = dict(
            expected_effect_allele=alt, expected_other_allele=ref, expected_canonical_rsid=site.rsid,
            expected_rsid_status="confirmed", expected_reason_tokens="", expected_review_buckets="",
            expected_disposition="PASS",
        )

        if key in leads:
            row = builder.row(site.rsid, site, alt, ref, f, beta, se, p)
            rid = add(row)
            truth.append(_truth(rid, case("genome_wide_significant"), "genome_wide_significant", site, row,
                                expected_classification="REFERENCE_ALIGNED", expected_transformation="NO_CHANGE",
                                expected_beta=row["BETA"], expected_odds_ratio=row["OR"], expected_eaf=row["FREQ"],
                                expected_pvalue=row["P"], basis="signal lead; aligned EA=ALT, OA=REF (FASTA/dbSNP)",
                                **aligned_expect))
            continue
        if category is None:
            o = aligned if rng.random() < 0.5 else swapped
            add(builder.row(site.rsid, site, o["EA"], o["OA"], o["eaf"], o["beta"], se, p))
            continue

        if category in {"aligned", "null_pvalue"}:
            row = builder.row(site.rsid, site, alt, ref, f, beta, se, p)
            rid = add(row)
            truth.append(_truth(rid, case(category), category, site, row,
                                expected_classification="REFERENCE_ALIGNED", expected_transformation="NO_CHANGE",
                                expected_beta=row["BETA"], expected_odds_ratio=row["OR"], expected_eaf=row["FREQ"],
                                expected_pvalue=row["P"], basis="EA=ALT, OA=REF at the GRCh37 FASTA REF; no change",
                                **aligned_expect))
        elif category in {"allele_swap", "swap_and_complement"}:
            ea, oa = (ref, alt) if category == "allele_swap" else (COMPLEMENT[ref], COMPLEMENT[alt])
            row = builder.row(site.rsid, site, ea, oa, swapped["eaf"], swapped["beta"], se, p)
            rid = add(row)
            truth.append(_truth(
                rid, case(category), category, site, row,
                expected_classification="ALLELE_SWAP_REQUIRED" if category == "allele_swap" else "SWAP_AND_COMPLEMENT_REQUIRED",
                expected_transformation="ALLELE_SWAP" if category == "allele_swap" else "SWAP_AND_COMPLEMENT",
                expected_beta=fmt(-float(row["BETA"])), expected_odds_ratio=fmt(1.0 / float(row["OR"]), 10),
                expected_eaf=f"{1.0 - float(row['FREQ']):.4f}", expected_pvalue=row["P"],
                basis="effect allele is the reference base"
                      + (" on the opposite strand" if category != "allele_swap" else "")
                      + "; documented swap: exchange EA/OA, negate beta, reciprocal OR, 1-EAF",
                **aligned_expect))
        elif category == "strand_complement":
            row = builder.row(site.rsid, site, COMPLEMENT[alt], COMPLEMENT[ref], f, beta, se, p)
            rid = add(row)
            truth.append(_truth(rid, case(category), category, site, row,
                                expected_classification="STRAND_COMPLEMENT_REQUIRED",
                                expected_transformation="STRAND_COMPLEMENT", expected_beta=row["BETA"],
                                expected_odds_ratio=row["OR"], expected_eaf=row["FREQ"], expected_pvalue=row["P"],
                                basis="non-palindromic alleles on the opposite strand; documented complement keeps "
                                      "effect identity: complement alleles, statistics unchanged",
                                **aligned_expect))
        elif category in {"palindromic_at", "palindromic_cg"}:
            row = builder.row(site.rsid, site, alt, ref, f, beta, se, p)
            rid = add(row)
            truth.append(_truth(rid, case(category), category, site, row,
                                expected_classification="PALINDROMIC_AMBIGUOUS",
                                expected_transformation="NOT_APPLIED_PALINDROMIC",
                                expected_effect_allele=row["A1"], expected_other_allele=row["A2"],
                                expected_beta=row["BETA"], expected_odds_ratio=row["OR"], expected_eaf=row["FREQ"],
                                expected_pvalue=row["P"], expected_disposition="REVIEW",
                                expected_reason_tokens="palindromic_ambiguous",
                                expected_review_buckets="review_strand_ambiguous", expected_canonical_rsid="NA",
                                expected_rsid_status="NA",
                                basis="A/T or C/G SNP: no silent strand inference; original values kept and quarantined"))
        elif category == "reference_mismatch":
            other = next(b for b in "ACGT" if b not in {ref, COMPLEMENT[ref]})
            ea, oa = other, COMPLEMENT[other]
            row = builder.row(site.rsid, site, ea, oa, f, beta, se, p)
            rid = add(row)
            truth.append(_truth(rid, case(category), category, site, row,
                                expected_classification="REFERENCE_MISMATCH",
                                expected_transformation="NOT_APPLIED_PALINDROMIC",
                                expected_effect_allele=ea, expected_other_allele=oa, expected_beta=row["BETA"],
                                expected_odds_ratio=row["OR"], expected_eaf=row["FREQ"], expected_pvalue=row["P"],
                                expected_disposition="REVIEW", expected_reason_tokens="",
                                expected_review_buckets="reference_mismatch", expected_canonical_rsid="NA",
                                expected_rsid_status="NA",
                                basis=f"neither allele nor its complement equals REF {ref}; mismatch outranks the "
                                      "resulting palindromic ambiguity; no guessed correction"))
        elif category == "duplicate_pair":
            row = builder.row(site.rsid, site, alt, ref, f, beta, se, p)
            for copy in (row, dict(row)):
                rid = add(copy)
                truth.append(_truth(rid, case(category), category, site, copy,
                                    expected_classification="REFERENCE_ALIGNED", expected_transformation="NO_CHANGE",
                                    expected_beta=copy["BETA"], expected_odds_ratio=copy["OR"],
                                    expected_eaf=copy["FREQ"], expected_pvalue=copy["P"],
                                    expected_effect_allele=alt, expected_other_allele=ref,
                                    expected_canonical_rsid=site.rsid, expected_rsid_status="confirmed",
                                    expected_disposition="REVIEW", expected_reason_tokens="duplicate_requires_review",
                                    expected_review_buckets="review_duplicate_variant",
                                    basis="exact duplicate chr:pos:EA:OA record; every member is reviewed"))
        elif category == "missing_rsid":
            row = builder.row("NA", site, alt, ref, f, beta, se, p)
            rid = add(row)
            truth.append(_truth(rid, case(category), category, site, row,
                                expected_classification="REFERENCE_ALIGNED", expected_transformation="NO_CHANGE",
                                expected_beta=row["BETA"], expected_odds_ratio=row["OR"], expected_eaf=row["FREQ"],
                                expected_pvalue=row["P"], basis="blank rsID at a dbSNP-157 site with matching "
                                "REF/ALT: documented backfill", **{**aligned_expect, "expected_rsid_status": "backfilled"}))
        elif category == "missing_se":
            row = builder.row(site.rsid, site, alt, ref, f, beta, None, p)
            rid = add(row)
            truth.append(_truth(rid, case(category), category, site, row,
                                expected_classification="REFERENCE_ALIGNED", expected_transformation="NO_CHANGE",
                                expected_beta=row["BETA"], expected_odds_ratio=row["OR"], expected_eaf=row["FREQ"],
                                expected_pvalue=row["P"], basis="QC profile: missing SE fails the filtered output",
                                **{**aligned_expect, "expected_disposition": "EXCLUDED",
                                   "expected_reason_tokens": "missing_se"}))
        elif category == "invalid_pvalue":
            row = builder.row(site.rsid, site, alt, ref, f, beta, se, "1.5")
            rid = add(row)
            truth.append(_truth(rid, case(category), category, site, row,
                                expected_classification="REFERENCE_ALIGNED", expected_transformation="NO_CHANGE",
                                expected_beta=row["BETA"], expected_odds_ratio=row["OR"], expected_eaf=row["FREQ"],
                                expected_pvalue="1.5", basis="raw-scale p-value above 1; below the DL-002 escalation "
                                "count, so excluded row by row", **{**aligned_expect, "expected_disposition": "EXCLUDED",
                                                                    "expected_reason_tokens": "invalid_pvalue"}))
        else:  # pragma: no cover - every planted category is handled above
            raise ValueError(f"unhandled planted category {category}")

    summary = {
        "label": SYNTHETIC_LABEL,
        "generator_version": GENERATOR_VERSION,
        "seed": config.seed,
        "variants": len(rows),
        "planted_rows": len(truth),
        "planted_by_category": {k: sum(1 for t in truth if t["category"] == k) for k in sorted({t["category"] for t in truth})},
        "signal_windows": len(windows),
        "genome_wide_significant_input_rows": sum(1 for r in rows if r["P"] != "1.5" and float(r["P"]) < 5e-8),
        "config": {"n_cases": config.n_cases, "n_controls": config.n_controls, "phenotype": config.phenotype,
                   "lead_z": config.lead_z, "signal_decay": config.signal_decay,
                   "plant_exclusion_cases": config.plant_exclusion_cases},
        "not_planted": {
            "liftover_failure": "no independent, reference-backed liftover-failure sites are available; not planted",
            "liftover_success": "evaluated on planted PASS rows whose rsID has a unique GRCh38 position in the "
                                "build-agent GRCh38 table",
        },
    }
    return GeneratedDataset(rows=rows, truth=truth, summary=summary)


def write_tsv(path: Path, rows: list[dict[str, str]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def harmoniser_mapping_yaml() -> str:
    return (
        "# SYNTHETIC VALIDATION DATA — column mapping for the synthetic input\n"
        "snp_id: SNP\nchr: CHR\npos: BP\neffect_allele: A1\nother_allele: A2\n"
        "effect_allele_frequency: FREQ\nbeta: BETA\nodds_ratio: OR\nse: SE\npvalue: P\npvalue_scale: raw\n"
    )


def study_yaml(config: SyntheticConfig) -> str:
    return (
        "# SYNTHETIC VALIDATION DATA — NOT REAL BIOLOGICAL DATA\n"
        f"phenotype_name: {config.phenotype}\nstudy_type: case_control\ngenome_build: GRCh37\n"
        f"study_accession: {config.study_accession}\nn_cases: {config.n_cases}\nn_controls: {config.n_controls}\n"
    )
