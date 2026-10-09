"""Lead-variant significance labels with explicit exploratory handling."""

from __future__ import annotations

from enum import Enum


class LocusLabel(str, Enum):
    GENOME_WIDE_SIGNIFICANT = "genome_wide_significant"
    SUGGESTIVE = "suggestive"
    EXPLORATORY = "exploratory"


def classify_locus(
    lead_p: float,
    genome_wide_threshold: float = 5e-8,
    suggestive_threshold: float = 1e-5,
) -> LocusLabel:
    """Classify a lead p-value without upgrading exploratory evidence."""
    if not 0 <= lead_p <= 1:
        raise ValueError("lead p-value must be between 0 and 1")
    if not 0 < genome_wide_threshold <= suggestive_threshold <= 1:
        raise ValueError("thresholds must satisfy 0 < genome-wide <= suggestive <= 1")
    if lead_p <= genome_wide_threshold:
        return LocusLabel.GENOME_WIDE_SIGNIFICANT
    if lead_p <= suggestive_threshold:
        return LocusLabel.SUGGESTIVE
    return LocusLabel.EXPLORATORY

