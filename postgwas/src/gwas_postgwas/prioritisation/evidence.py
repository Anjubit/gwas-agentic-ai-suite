"""Evidence-tier definitions for transparent candidate-gene ranking."""

from __future__ import annotations

from enum import IntEnum


class EvidenceTier(IntEnum):
    CODING_OR_PROTEIN_ALTERING = 1
    DIRECT_OVERLAP = 2
    NEAREST_GENE = 3
    PROXIMITY_ONLY = 4


TIER_NAMES = {
    EvidenceTier.CODING_OR_PROTEIN_ALTERING: "tier_1_coding_or_protein_altering",
    EvidenceTier.DIRECT_OVERLAP: "tier_2_direct_overlap",
    EvidenceTier.NEAREST_GENE: "tier_3_nearest_gene",
    EvidenceTier.PROXIMITY_ONLY: "tier_4_proximity_only",
}


def tier_for_method(mapping_method: str) -> EvidenceTier:
    mapping = {
        "coding_consequence": EvidenceTier.CODING_OR_PROTEIN_ALTERING,
        "overlap": EvidenceTier.DIRECT_OVERLAP,
        "nearest": EvidenceTier.NEAREST_GENE,
        "proximity": EvidenceTier.PROXIMITY_ONLY,
    }
    try:
        return mapping[mapping_method]
    except KeyError as exc:
        raise ValueError(f"Unsupported evidence method: {mapping_method}") from exc

