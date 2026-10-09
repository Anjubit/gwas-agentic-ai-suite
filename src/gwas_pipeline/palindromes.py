"""Palindromic (A/T, C/G) SNP policy.

A reference-sequence comparison cannot tell an allele swap from a strand flip for a palindromic
SNP, so GWASLab's check_ref/flip_allele_stats correction for such rows is a strand guess
(gwas-agentic-ai audit M1). This module overrides that guess deterministically:

- default: the row keeps its ORIGINAL alleles and statistics and is quarantined for review;
- optional EAF rule (off by default): resolve the strand only when the study MAF and the reference
  MAF are both <= ``maf_threshold`` and the study EAF points the same way as the reference allele
  frequency under exactly one strand hypothesis. The result is aligned to EA=ALT, OA=REF.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

_COMPLEMENT = {"A": "T", "T": "A", "C": "G", "G": "C"}
_PALINDROMIC_PAIRS = {frozenset("AT"), frozenset("CG")}
# Reference statuses that are not an orientation question; they are never relabelled or resolved.
_NON_ORIENTATION_STATUSES = {
    "REFERENCE_MISMATCH",
    "REFERENCE_AMBIGUOUS",
    "REFERENCE_NOT_EVALUATED",
    "REFERENCE_UNSUPPORTED_STATUS",
}


@dataclass(frozen=True, slots=True)
class ReferenceAlleleFrequency:
    ref: str
    alt: str
    alt_frequency: float


@dataclass(frozen=True, slots=True)
class PalindromeDecision:
    resolution: str  # "quarantined" | "resolved_eaf"
    detail: str
    effect_allele: str
    other_allele: str
    flip_statistics: bool = False
    transformation: str | None = None


ReferenceLookup = Callable[[str, int, Iterable[str]], "ReferenceAlleleFrequency | None"]


def is_palindromic(effect_allele: object, other_allele: object) -> bool:
    a, b = str(effect_allele).upper(), str(other_allele).upper()
    return len(a) == 1 and len(b) == 1 and frozenset((a, b)) in _PALINDROMIC_PAIRS


def _quarantine(effect_allele: str, other_allele: str, detail: str) -> PalindromeDecision:
    return PalindromeDecision("quarantined", detail, effect_allele, other_allele)


def decide_palindrome(
    effect_allele: str,
    other_allele: str,
    eaf: float | None,
    reference: ReferenceAlleleFrequency | None,
    *,
    enabled: bool,
    maf_threshold: float,
) -> PalindromeDecision:
    """Decide one palindromic row from its ORIGINAL (pre-GWASLab) alleles and EAF."""
    ea, oa = effect_allele.upper(), other_allele.upper()
    if not enabled:
        return _quarantine(ea, oa, "eaf_rule_disabled")
    if eaf is None or pd.isna(eaf) or not 0.0 <= eaf <= 1.0:
        return _quarantine(ea, oa, "missing_eaf")
    if reference is None:
        return _quarantine(ea, oa, "no_reference_af")
    if {reference.ref, reference.alt} != {ea, oa}:
        return _quarantine(ea, oa, "reference_alleles_differ")
    if min(eaf, 1.0 - eaf) > maf_threshold:
        return _quarantine(ea, oa, "study_maf_above_threshold")
    af = reference.alt_frequency
    if min(af, 1.0 - af) > maf_threshold:
        return _quarantine(ea, oa, "reference_maf_above_threshold")

    # Frequency of the study's effect-allele letter if the study reports the forward strand.
    forward_frequency = af if ea == reference.alt else 1.0 - af
    forward = (eaf - 0.5) * (forward_frequency - 0.5) > 0
    effect_on_forward_strand = ea if forward else _COMPLEMENT[ea]
    flip = effect_on_forward_strand == reference.ref
    transformation = {
        (True, False): "NO_CHANGE",
        (True, True): "ALLELE_SWAP",
        (False, False): "STRAND_COMPLEMENT",
        (False, True): "SWAP_AND_COMPLEMENT",
    }[(forward, flip)]
    return PalindromeDecision(
        "resolved_eaf",
        "forward_strand" if forward else "reverse_strand",
        reference.alt,
        reference.ref,
        flip_statistics=flip,
        transformation=transformation,
    )


def _number(value: object) -> float | None:
    parsed = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    return None if pd.isna(parsed) else float(parsed)


def _in_column_dtype(column: pd.Series, value: float | None) -> object:
    """Cast to the column's numeric dtype so assignment never upcasts it (e.g. GWASLab float32 EAF)."""
    if pd.api.types.is_float_dtype(column.dtype):
        return column.dtype.type("nan" if value is None else value)
    return value


def apply_palindrome_policy(
    before: pd.DataFrame,
    after: pd.DataFrame,
    *,
    enabled: bool,
    maf_threshold: float,
    reference_lookup: ReferenceLookup | None,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Override GWASLab's correction for palindromic rows, joined by source_row_id.

    ``before`` holds the original values (before check_ref/flip_allele_stats); ``after`` holds
    the GWASLab-corrected state. Non-palindromic rows are returned unchanged.
    """
    original = before.set_index("source_row_id")
    updated = after.copy()
    updated["palindrome_resolution"] = "not_palindromic"
    updated["palindrome_decision"] = "NA"
    updated["palindrome_reference_af"] = "NA"
    details: Counter[str] = Counter()
    counts = Counter()
    for idx, row_id in updated["source_row_id"].items():
        source = original.loc[row_id]
        ea, oa = str(source["effect_allele"]).upper(), str(source["other_allele"]).upper()
        if not is_palindromic(ea, oa):
            continue
        reference = None
        if enabled and reference_lookup is not None:
            position = _number(source["pos"])
            if position is not None:
                reference = reference_lookup(str(source["chr"]), int(position), (ea, oa))
        eaf = _number(source["effect_allele_frequency"])
        status = str(updated.at[idx, "reference_alignment_status"]) if "reference_alignment_status" in updated.columns else "NA"
        if status in _NON_ORIENTATION_STATUSES:
            # Mismatch/unresolved reference evidence outranks strand ambiguity: keep the status.
            decision = _quarantine(ea, oa, status.lower())
        else:
            decision = decide_palindrome(ea, oa, eaf, reference, enabled=enabled, maf_threshold=maf_threshold)

        beta, odds_ratio, zscore = (_number(source.get(field)) for field in ("beta", "odds_ratio", "zscore"))
        if decision.flip_statistics:
            beta = None if beta is None else -beta
            zscore = None if zscore is None else -zscore
            eaf = None if eaf is None else 1.0 - eaf
            odds_ratio = None if odds_ratio is None or odds_ratio <= 0 else 1.0 / odds_ratio
        updated.at[idx, "effect_allele"] = decision.effect_allele
        updated.at[idx, "other_allele"] = decision.other_allele
        for field, value in (("effect_allele_frequency", eaf), ("beta", beta), ("odds_ratio", odds_ratio), ("zscore", zscore)):
            if field in updated.columns:
                updated.at[idx, field] = _in_column_dtype(updated[field], value)
        resolved = decision.resolution == "resolved_eaf"
        if "allele_transformation" in updated.columns:
            updated.at[idx, "allele_transformation"] = decision.transformation if resolved else "NOT_APPLIED_PALINDROMIC"
        if "reference_alignment_status" in updated.columns and status not in _NON_ORIENTATION_STATUSES:
            updated.at[idx, "reference_alignment_status"] = "PALINDROMIC_RESOLVED_EAF" if resolved else "PALINDROMIC_AMBIGUOUS"
        updated.at[idx, "palindrome_resolution"] = decision.resolution
        updated.at[idx, "palindrome_decision"] = decision.detail
        if reference is not None:
            updated.at[idx, "palindrome_reference_af"] = f"{reference.alt_frequency:.6g}"
        counts[decision.resolution] += 1
        details[decision.detail] += 1
    summary = {
        "palindromic": int(sum(counts.values())),
        "quarantined": int(counts["quarantined"]),
        "resolved_eaf": int(counts["resolved_eaf"]),
        "details": dict(details),
    }
    return updated, summary


class VcfAlleleFrequencyLookup:
    """Reference ALT frequency from a tabix-indexed sites VCF (INFO/AF), biallelic SNPs only."""

    def __init__(self, path: str | Path) -> None:
        import pysam

        self._vcf = pysam.VariantFile(str(path))

    def __call__(self, chrom: str, pos: int, alleles: Iterable[str]) -> ReferenceAlleleFrequency | None:
        wanted = {allele.upper() for allele in alleles}
        matches = []
        try:
            records = list(self._vcf.fetch(str(chrom), pos - 1, pos))
        except ValueError:
            return None
        for record in records:
            if record.pos != pos or record.alts is None or len(record.alts) != 1:
                continue
            ref, alt = record.ref.upper(), record.alts[0].upper()
            if {ref, alt} != wanted or "AF" not in record.info:
                continue
            matches.append(ReferenceAlleleFrequency(ref=ref, alt=alt, alt_frequency=float(record.info["AF"][0])))
        return matches[0] if len(matches) == 1 else None
