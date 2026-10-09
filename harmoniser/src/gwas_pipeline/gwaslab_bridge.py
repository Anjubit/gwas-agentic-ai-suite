from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


class GWASLabStateError(RuntimeError):
    """Raised when GWASLab state cannot be mapped back without ambiguity."""


@dataclass(frozen=True, slots=True)
class TransformationCounts:
    no_change: int
    allele_swap: int
    strand_complement: int
    swap_and_complement: int

    def to_dict(self) -> dict[str, int]:
        return {
            "NO_CHANGE": self.no_change,
            "ALLELE_SWAP": self.allele_swap,
            "STRAND_COMPLEMENT": self.strand_complement,
            "SWAP_AND_COMPLEMENT": self.swap_and_complement,
        }


_COMPLEMENT = str.maketrans("ACGT", "TGCA")


def classify_reference_status(value: object) -> str:
    text = str(value)
    if len(text) != 7 or not text.isdigit():
        raise GWASLabStateError(f"Unexpected GWASLab STATUS value: {value!r}")
    category = text[-2]
    return {
        "0": "REFERENCE_ALIGNED",
        "3": "ALLELE_SWAP_REQUIRED",
        "4": "STRAND_COMPLEMENT_REQUIRED",
        "5": "SWAP_AND_COMPLEMENT_REQUIRED",
        "6": "REFERENCE_AMBIGUOUS",
        "7": "REFERENCE_AMBIGUOUS",
        "8": "REFERENCE_MISMATCH",
        "9": "REFERENCE_NOT_EVALUATED",
    }.get(category, "REFERENCE_UNSUPPORTED_STATUS")


def _clean_allele(value: object) -> str:
    if value is None or pd.isna(value):
        return "NA"
    return str(value).upper()


def classify_allele_transformation(
    before_effect: object,
    before_other: object,
    after_effect: object,
    after_other: object,
) -> str:
    before = (_clean_allele(before_effect), _clean_allele(before_other))
    after = (_clean_allele(after_effect), _clean_allele(after_other))
    if after == before:
        return "NO_CHANGE"
    if after == (before[1], before[0]):
        return "ALLELE_SWAP"
    complemented = (before[0].translate(_COMPLEMENT), before[1].translate(_COMPLEMENT))
    if after == complemented:
        return "STRAND_COMPLEMENT"
    if after == (complemented[1], complemented[0]):
        return "SWAP_AND_COMPLEMENT"
    raise GWASLabStateError(
        "Unsupported allele transformation: "
        f"{before[0]}/{before[1]} -> {after[0]}/{after[1]}"
    )


def _validated_state(work: pd.DataFrame, state: pd.DataFrame) -> pd.DataFrame:
    if "source_row_id" not in work.columns:
        raise GWASLabStateError("Local dataframe is missing source_row_id")
    if "SNPID" not in state.columns:
        raise GWASLabStateError("GWASLab dataframe is missing SNPID/source_row_id")
    expected = work["source_row_id"].astype(str)
    observed = state["SNPID"].astype(str)
    if expected.duplicated().any():
        raise GWASLabStateError("source_row_id is not unique in the local dataframe")
    if observed.duplicated().any():
        raise GWASLabStateError("source_row_id is not unique in the GWASLab dataframe")
    missing = sorted(set(expected) - set(observed))
    unexpected = sorted(set(observed) - set(expected))
    if missing or unexpected:
        raise GWASLabStateError(
            f"GWASLab row identity mismatch; missing={missing[:5]}, unexpected={unexpected[:5]}"
        )
    return state.assign(SNPID=observed).set_index("SNPID").loc[expected]


def map_status_by_row_id(
    work: pd.DataFrame,
    state: pd.DataFrame,
    *,
    target_column: str,
) -> pd.DataFrame:
    if "STATUS" not in state.columns:
        raise GWASLabStateError("GWASLab dataframe is missing STATUS")
    aligned = _validated_state(work, state)
    updated = work.copy()
    updated[target_column] = aligned["STATUS"].astype(str).to_numpy()
    return updated


def map_corrected_state_by_row_id(work: pd.DataFrame, state: pd.DataFrame) -> pd.DataFrame:
    field_map = {
        "EA": "effect_allele",
        "NEA": "other_allele",
        "EAF": "effect_allele_frequency",
        "BETA": "beta",
        "OR": "odds_ratio",
        "SE": "se",
        "Z": "zscore",
        "CHR": "chr",
        "POS": "pos",
        "STATUS": "gwaslab_status_after_flip",
    }
    required = {"EA", "NEA", "CHR", "POS", "STATUS"}
    missing = sorted(required - set(state.columns))
    if missing:
        raise GWASLabStateError(f"GWASLab corrected state is missing required fields: {missing}")
    aligned = _validated_state(work, state)
    updated = work.copy()
    before_effect = updated["effect_allele"].copy()
    before_other = updated["other_allele"].copy()
    for source, target in field_map.items():
        if source in aligned.columns:
            updated[target] = aligned[source].to_numpy()
    updated["allele_transformation"] = [
        classify_allele_transformation(before_ea, before_oa, after_ea, after_oa)
        for before_ea, before_oa, after_ea, after_oa in zip(
            before_effect,
            before_other,
            updated["effect_allele"],
            updated["other_allele"],
        )
    ]
    return updated


def transformation_counts(frame: pd.DataFrame) -> TransformationCounts:
    counts = frame["allele_transformation"].value_counts()
    return TransformationCounts(
        no_change=int(counts.get("NO_CHANGE", 0)),
        allele_swap=int(counts.get("ALLELE_SWAP", 0)),
        strand_complement=int(counts.get("STRAND_COMPLEMENT", 0)),
        swap_and_complement=int(counts.get("SWAP_AND_COMPLEMENT", 0)),
    )
