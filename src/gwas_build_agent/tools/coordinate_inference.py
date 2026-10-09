from __future__ import annotations

import csv
import hashlib
import math
import random
import re
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from gwas_build_agent.exceptions import ReferenceError
from gwas_build_agent.models import BuildDetectionResult, Evidence
from gwas_build_agent.reference import normalize_chrom, open_reference
from gwas_build_agent.reference.provider import normalize_variant_id
from .column_detector import detect_columns
from .io_utils import open_text


# Seed of the reproducible random variant sample (recorded in diagnostics["sampling"]).
DEFAULT_SAMPLE_SEED = 42


@dataclass(frozen=True)
class InferenceConfig:
    sample_size: int = 10000
    seed: int = DEFAULT_SAMPLE_SEED
    min_evaluable: int = 1000
    high_match_rate: float = 0.95
    high_margin: float = 0.20
    medium_match_rate: float = 0.70
    medium_margin: float = 0.10

    def __post_init__(self) -> None:
        if self.sample_size < 1:
            raise ValueError("sample_size must be at least 1")
        if self.min_evaluable < 1:
            raise ValueError("min_evaluable must be at least 1")
        for name, value in (
            ("high_match_rate", self.high_match_rate),
            ("high_margin", self.high_margin),
            ("medium_match_rate", self.medium_match_rate),
            ("medium_margin", self.medium_margin),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.high_match_rate < self.medium_match_rate:
            raise ValueError(
                "high_match_rate must be greater than or equal to medium_match_rate"
            )
        if self.high_margin < self.medium_margin:
            raise ValueError(
                "high_margin must be greater than or equal to medium_margin"
            )


def _split(line: str, delimiter: str) -> list[str]:
    if delimiter == "whitespace":
        return re.split(r"\s+", line.strip())
    return next(csv.reader([line.rstrip("\n\r")], delimiter=delimiter))


def infer_from_coordinates(
    path: str | Path,
    grch37_reference: str | Path,
    grch38_reference: str | Path,
    config: InferenceConfig | None = None,
) -> BuildDetectionResult:
    config = config or InferenceConfig()
    try:
        detected = detect_columns(path)
    except (OSError, ValueError) as exc:
        return BuildDetectionResult(
            status="ERROR",
            genome_build="UNKNOWN",
            confidence="NONE",
            method="summary_input",
            warnings=[f"Could not inspect summary-statistics columns: {exc}"],
        )
    mapping = detected.mapping
    if "chromosome" not in mapping or "position" not in mapping:
        return BuildDetectionResult(
            status="UNKNOWN", genome_build="UNKNOWN", confidence="NONE", method="coordinate_inference",
            warnings=["Coordinate inference requires recognizable chromosome and position columns."],
            diagnostics={"detected_columns": mapping},
        )
    has_id = "variant_id" in mapping
    idx = {name: detected.columns.index(col) for name, col in mapping.items()}
    # Seeded reservoir sample over ALL usable rows (Algorithm R), so position-sorted files are
    # not represented by their first chromosome only (audit M4).
    sampled: list[tuple[str | None, str, int]] = []
    rng = random.Random(config.seed)
    usable = 0
    malformed = 0
    found_header = False
    with open_text(path) as handle:
        for line in handle:
            if not line.strip() or line.startswith("##"):
                continue
            candidate = line.lstrip("#").rstrip("\n\r")
            fields = _split(candidate, detected.delimiter)
            if not found_header:
                if fields == detected.columns:
                    found_header = True
                continue
            if line.startswith("#"):
                continue
            row = fields
            try:
                chrom = normalize_chrom(row[idx["chromosome"]])
                pos = int(float(row[idx["position"]]))
                vid = (
                    normalize_variant_id(row[idx["variant_id"]])
                    if has_id and idx["variant_id"] < len(row)
                    else None
                )
            except Exception:
                malformed += 1
                continue
            if chrom is None or pos <= 0:
                malformed += 1
                continue
            usable += 1
            variant = (vid or None, chrom, pos)
            if len(sampled) < config.sample_size:
                sampled.append(variant)
            else:
                slot = rng.randrange(usable)
                if slot < config.sample_size:
                    sampled[slot] = variant
    sampling = {
        "method": "seeded_reservoir",
        "seed": config.seed,
        "sample_size": config.sample_size,
        "variants_usable": usable,
        "complete": usable <= config.sample_size,
        "chromosomes_sampled": sorted({chrom for _, chrom, _ in sampled}, key=lambda c: (not c.isdigit(), int(c) if c.isdigit() else 0, c)),
        "sample_digest": hashlib.sha256(
            "\n".join(f"{v or ''}\t{c}\t{p}" for v, c, p in sorted(sampled, key=lambda s: (s[1], s[2], s[0] or ""))).encode()
        ).hexdigest(),
    }

    if not sampled:
        return BuildDetectionResult(
            status="UNKNOWN", genome_build="UNKNOWN", confidence="NONE", method="coordinate_inference",
            warnings=["No usable variants were found for coordinate inference."],
            diagnostics={"malformed_rows": malformed, "detected_columns": mapping, "sampling": sampling},
        )

    ids = {v[0] for v in sampled if v[0]}
    coordinate_queries = {
        (chrom, pos)
        for vid, chrom, pos in sampled
        if vid is None
    }
    try:
        with ExitStack() as stack:
            r37 = stack.enter_context(open_reference(grch37_reference))
            r38 = stack.enter_context(open_reference(grch38_reference))
            lookup37 = r37.lookup(ids, coordinate_queries)
            lookup38 = r38.lookup(ids, coordinate_queries)
    except ReferenceError as exc:
        return BuildDetectionResult(
            status="ERROR",
            genome_build="UNKNOWN",
            confidence="NONE",
            method="reference_loading",
            warnings=[str(exc)],
            diagnostics={
                "variants_sampled": len(sampled),
                "malformed_rows": malformed,
                "detected_columns": mapping,
                "grch37_reference": str(grch37_reference),
                "grch38_reference": str(grch38_reference),
            },
        )

    matches37 = matches38 = evaluable = 0
    ids_found37 = set(lookup37.id_coordinates)
    ids_found38 = set(lookup38.id_coordinates)
    ids_found_both = ids_found37 & ids_found38
    ids_found_either = ids_found37 | ids_found38
    reference_warnings: list[str] = []
    for label, lookup in (("GRCh37", lookup37), ("GRCh38", lookup38)):
        if lookup.skipped_no_variant_id_rows is None and lookup.malformed_rows:
            reference_warnings.append(
                f"{label} reference ignored {lookup.malformed_rows} row(s) that are malformed or have no "
                "variant ID (legacy index; rebuild it to separate the two counts)."
            )
            continue
        if lookup.skipped_no_variant_id_rows:
            reference_warnings.append(
                f"{label} reference skipped {lookup.skipped_no_variant_id_rows} row(s) with no variant ID "
                "(not malformed; unusable for ID lookups)."
            )
        if lookup.malformed_rows:
            reference_warnings.append(
                f"{label} reference ignored {lookup.malformed_rows} malformed row(s)."
            )
    if ids and coordinate_queries:
        mode = "mixed_rsid_and_coordinate"
    elif ids:
        mode = "rsid_coordinate"
    else:
        mode = "coordinate_only"
    for vid, chrom, pos in sampled:
        coordinate = (chrom, pos)
        if vid:
            hits37 = lookup37.id_coordinates.get(vid, set())
            hits38 = lookup38.id_coordinates.get(vid, set())
            if not hits37 and not hits38:
                continue
            evaluable += 1
            if coordinate in hits37:
                matches37 += 1
            if coordinate in hits38:
                matches38 += 1
        else:
            h37 = coordinate in lookup37.coordinates_found
            h38 = coordinate in lookup38.coordinates_found
            if not h37 and not h38:
                continue
            evaluable += 1
            matches37 += int(h37)
            matches38 += int(h38)

    rate37 = matches37 / evaluable if evaluable else 0.0
    rate38 = matches38 / evaluable if evaluable else 0.0
    winner = "GRCh37" if rate37 > rate38 else "GRCh38" if rate38 > rate37 else "AMBIGUOUS"
    best = max(rate37, rate38)
    margin = abs(rate37 - rate38)

    diagnostics = {
        "sampling": sampling,
        "variants_sampled": len(sampled),
        "variants_evaluable": evaluable,
        "malformed_rows": malformed,
        "match_mode": mode,
        "variant_ids_requested": len(ids),
        "variant_ids_found_grch37": len(ids_found37),
        "variant_ids_found_grch38": len(ids_found38),
        "variant_ids_found_both": len(ids_found_both),
        "variant_ids_found_either": len(ids_found_either),
        "grch37_matches": matches37,
        "grch38_matches": matches38,
        "grch37_match_rate": round(rate37, 6),
        "grch38_match_rate": round(rate38, 6),
        "match_rate_margin": round(margin, 6),
        "thresholds": {
            "min_evaluable": config.min_evaluable,
            "high_match_rate": config.high_match_rate,
            "high_margin": config.high_margin,
            "medium_match_rate": config.medium_match_rate,
            "medium_margin": config.medium_margin,
        },
        "detected_columns": mapping,
        "references": {
            "GRCh37": lookup37.to_dict(),
            "GRCh38": lookup38.to_dict(),
        },
    }

    if evaluable < config.min_evaluable:
        return BuildDetectionResult(
            status="UNKNOWN", genome_build="UNKNOWN", confidence="NONE", method="coordinate_inference",
            warnings=reference_warnings + [
                f"Only {evaluable} variants were evaluable; "
                f"minimum is {config.min_evaluable}."
            ],
            diagnostics=diagnostics,
        )
    if winner == "AMBIGUOUS" or margin < config.medium_margin or best < config.medium_match_rate:
        return BuildDetectionResult(
            status="AMBIGUOUS", genome_build="AMBIGUOUS", confidence="LOW", method="coordinate_concordance",
            warnings=reference_warnings + [
                "Reference support is not sufficiently separated to make a "
                "safe build call."
            ],
            diagnostics=diagnostics,
        )

    confidence = "HIGH" if best >= config.high_match_rate and margin >= config.high_margin else "MEDIUM"
    if mode == "coordinate_only" and confidence == "HIGH":
        confidence = "MEDIUM"
    evidence = [Evidence(
        source="reference",
        field="coordinate_concordance",
        value=f"{winner}: best_rate={best:.4f}, margin={margin:.4f}",
        normalized_build=winner,
        strength="strong" if confidence == "HIGH" else "moderate",
        details=diagnostics,
    )]
    warnings = list(reference_warnings)
    if mode == "coordinate_only":
        warnings.append("No variant IDs were available; coordinate-only inference is less specific and confidence is capped at MEDIUM.")
    return BuildDetectionResult(
        status="BUILD_INFERRED", genome_build=winner, confidence=confidence,
        method="coordinate_concordance", evidence=evidence, warnings=warnings,
        diagnostics=diagnostics,
    )
