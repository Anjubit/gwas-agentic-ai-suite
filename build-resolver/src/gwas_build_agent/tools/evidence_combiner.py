from __future__ import annotations

from collections import defaultdict

from gwas_build_agent.models import BuildDetectionResult, Evidence


def combine_explicit_evidence(
    metadata: list[Evidence],
    header: list[Evidence],
    filename: list[Evidence],
    warnings: list[str] | None = None,
) -> BuildDetectionResult:
    warnings = list(warnings or [])
    strong = metadata + header
    strong_builds = {e.normalized_build for e in strong if e.normalized_build}
    if len(strong_builds) > 1:
        return BuildDetectionResult(
            status="AMBIGUOUS", genome_build="AMBIGUOUS", confidence="LOW",
            method="conflicting_explicit_evidence", evidence=strong + filename,
            warnings=warnings + ["Strong metadata/header evidence conflicts."],
        )
    if strong:
        chosen = strong[0].normalized_build or "UNKNOWN"
        weak_builds = {e.normalized_build for e in filename if e.normalized_build}
        if weak_builds and chosen not in weak_builds:
            warnings.append("Filename evidence conflicts with stronger metadata/header evidence and was ignored.")
        method = "metadata" if metadata else "header"
        # A label is a claim, not reference evidence: it stays LOW until coordinate
        # validation against both reference builds confirms it.
        return BuildDetectionResult(
            status="BUILD_DETECTED", genome_build=chosen, confidence="LOW",
            method=method, evidence=strong + filename, warnings=warnings,
            review_reasons=["label_only_unvalidated"],
        )
    if filename:
        chosen = filename[0].normalized_build or "UNKNOWN"
        return BuildDetectionResult(
            status="BUILD_DETECTED", genome_build=chosen, confidence="LOW",
            method="filename", evidence=filename, warnings=warnings,
            review_reasons=["label_only_unvalidated"],
        )
    return BuildDetectionResult(
        status="UNKNOWN", genome_build="UNKNOWN", confidence="NONE",
        method="none", evidence=[], warnings=warnings,
    )
