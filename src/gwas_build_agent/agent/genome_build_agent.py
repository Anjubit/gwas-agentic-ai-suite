from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from dataclasses import asdict as _asdict

from gwas_build_agent import __version__, cache
from gwas_build_agent.models import BuildDetectionResult
from gwas_build_agent.tools.coordinate_inference import DEFAULT_SAMPLE_SEED, InferenceConfig, infer_from_coordinates
from gwas_build_agent.tools.evidence_combiner import combine_explicit_evidence
from gwas_build_agent.tools.filename_detector import detect_filename
from gwas_build_agent.tools.header_detector import detect_header
from gwas_build_agent.tools.metadata_reader import read_metadata_evidence, sidecar_match


class GenomeBuildAgent:
    """Deterministic genome-build resolver.

    The agent orchestrates explicit evidence and, when requested, reference-backed
    coordinate inference. It never uses an LLM to decide the build.
    """

    def _discover_sidecar(self, summary_path: Path) -> Path | None:
        candidates = [
            Path(str(summary_path) + "-meta.yaml"),
            summary_path.with_name(summary_path.name + ".meta.yaml"),
        ]
        # A few repositories strip compression in sidecar names.
        stem = summary_path.name
        for suffix in (".gz", ".bgz", ".bz2", ".xz"):
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
        candidates.extend([
            summary_path.with_name(stem + "-meta.yaml"),
            summary_path.with_name(stem + ".meta.yaml"),
        ])
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return None

    @staticmethod
    def _infer_cached(summary, grch37_reference, grch38_reference, config, cache_dir) -> BuildDetectionResult:
        """Coordinate inference, cached by input + reference checksums and the full configuration."""
        directory = cache.resolve_cache_dir(cache_dir)
        if directory is None:
            result = infer_from_coordinates(summary, grch37_reference, grch38_reference, config=config)
            result.diagnostics["cache"] = {"enabled": False}
            return result
        try:
            checksums = {
                "summary_sha256": cache.file_sha256(summary),
                "grch37_reference_sha256": cache.file_sha256(grch37_reference),
                "grch38_reference_sha256": cache.file_sha256(grch38_reference),
            }
        except OSError:
            # Unreadable inputs: let inference report the error itself; nothing is cached.
            result = infer_from_coordinates(summary, grch37_reference, grch38_reference, config=config)
            result.diagnostics["cache"] = {"enabled": True, "hit": False, "error": "checksum_unavailable"}
            return result
        key = cache.cache_key({"agent_version": __version__, "checksums": checksums, "config": _asdict(config)})
        stored = cache.load(directory, key)
        if stored is not None:
            result = BuildDetectionResult.from_dict(stored)
            hit = True
        else:
            result = infer_from_coordinates(summary, grch37_reference, grch38_reference, config=config)
            if result.status != "ERROR":
                cache.store(directory, key, result.to_dict())
            hit = False
        result.diagnostics["cache"] = {"enabled": True, "hit": hit, "key": key, "checksums": checksums}
        return result

    def detect(
        self,
        summary_path: str | Path,
        *,
        metadata_path: str | Path | None = None,
        infer_coordinates: bool = False,
        grch37_reference: str | Path | None = None,
        grch38_reference: str | Path | None = None,
        sample_size: int = 10000,
        min_evaluable: int = 1000,
        min_match_rate: float = 0.70,
        min_match_rate_difference: float = 0.10,
        validate_coordinates: bool = False,
        sample_seed: int = DEFAULT_SAMPLE_SEED,
        cache_dir: str | Path | None = None,
    ) -> BuildDetectionResult:
        return _finalise_review(self._detect(
            summary_path,
            metadata_path=metadata_path,
            infer_coordinates=infer_coordinates,
            grch37_reference=grch37_reference,
            grch38_reference=grch38_reference,
            sample_size=sample_size,
            min_evaluable=min_evaluable,
            min_match_rate=min_match_rate,
            min_match_rate_difference=min_match_rate_difference,
            validate_coordinates=validate_coordinates,
            sample_seed=sample_seed,
            cache_dir=cache_dir,
        ))

    def _detect(
        self,
        summary_path: str | Path,
        *,
        metadata_path: str | Path | None,
        infer_coordinates: bool,
        grch37_reference: str | Path | None,
        grch38_reference: str | Path | None,
        sample_size: int,
        min_evaluable: int,
        min_match_rate: float,
        min_match_rate_difference: float,
        validate_coordinates: bool,
        sample_seed: int,
        cache_dir: str | Path | None,
    ) -> BuildDetectionResult:
        summary = Path(summary_path)
        if not summary.exists():
            return BuildDetectionResult(
                status="ERROR", genome_build="UNKNOWN", confidence="NONE", method="input",
                warnings=[f"Summary-statistics file not found: {summary}"],
            )

        meta = Path(metadata_path) if metadata_path else self._discover_sidecar(summary)
        metadata_ev, meta_warnings = read_metadata_evidence(meta)
        header_ev, header_warnings = detect_header(summary)
        filename_ev = detect_filename(summary)
        warnings = meta_warnings + header_warnings

        if meta is not None:
            linkage = sidecar_match(summary, meta)
            if linkage is False:
                warnings.append(
                    "The supplied metadata filename does not clearly match the summary-statistics filename; verify sidecar association."
                )

        explicit = combine_explicit_evidence(metadata_ev, header_ev, filename_ev, warnings)
        explicit.diagnostics.update({
            "summary_path": str(summary),
            "metadata_path": str(meta) if meta else None,
            "metadata_sidecar_match": sidecar_match(summary, meta) if meta else None,
        })

        refs_ready = grch37_reference is not None and grch38_reference is not None
        should_infer = infer_coordinates and refs_ready and (
            explicit.status == "UNKNOWN" or explicit.method == "filename"
        )
        should_validate = validate_coordinates and refs_ready and explicit.genome_build in {"GRCh37", "GRCh38"}

        if should_infer or should_validate:
            try:
                config = InferenceConfig(
                    sample_size=sample_size,
                    min_evaluable=min_evaluable,
                    medium_match_rate=min_match_rate,
                    medium_margin=min_match_rate_difference,
                    seed=sample_seed,
                )
            except ValueError as exc:
                return BuildDetectionResult(
                    status="ERROR",
                    genome_build="UNKNOWN",
                    confidence="NONE",
                    method="configuration",
                    warnings=[str(exc)],
                    diagnostics={"explicit_result": explicit.to_dict()},
                )
            inferred = self._infer_cached(summary, grch37_reference, grch38_reference, config, cache_dir)
            inferred.diagnostics["explicit_result"] = {
                "status": explicit.status,
                "genome_build": explicit.genome_build,
                "confidence": explicit.confidence,
                "method": explicit.method,
            }

            if should_validate:
                if inferred.genome_build in {"GRCh37", "GRCh38"} and inferred.genome_build != explicit.genome_build:
                    return BuildDetectionResult(
                        status="AMBIGUOUS", genome_build="AMBIGUOUS", confidence="LOW",
                        method="explicit_vs_coordinate_conflict",
                        evidence=explicit.evidence + inferred.evidence,
                        warnings=explicit.warnings + inferred.warnings + [
                            f"Explicit evidence indicates {explicit.genome_build}, but coordinate validation indicates {inferred.genome_build}."
                        ],
                        diagnostics={"explicit": explicit.to_dict(), "coordinate": inferred.to_dict()},
                        review_reasons=["label_coordinate_conflict"],
                    )
                explicit.warnings.extend(inferred.warnings)
                explicit.diagnostics["coordinate_validation"] = inferred.diagnostics
                if inferred.genome_build == explicit.genome_build:
                    # The label is confirmed; confidence comes from the reference evidence alone.
                    explicit.evidence.extend(inferred.evidence)
                    explicit.confidence = inferred.confidence
                    explicit.method = f"{explicit.method}+coordinate_validation"
                    explicit.review_reasons = []
                    return explicit
                # Validation was requested but could not confirm the label (UNKNOWN,
                # AMBIGUOUS or ERROR): never fall back to trusting the label.
                explicit.confidence = "LOW"
                explicit.review_reasons = [f"coordinate_validation_{inferred.status.lower()}"]
                explicit.warnings.append(
                    f"Coordinate validation was requested but returned {inferred.status}; "
                    f"the {explicit.genome_build} label is unconfirmed."
                )
                return explicit

            if should_infer:
                if inferred.status == "BUILD_INFERRED":
                    # Reference evidence is stronger than filename-only evidence.
                    if explicit.method == "filename" and explicit.genome_build != inferred.genome_build:
                        inferred.warnings.append(
                            f"Weak filename evidence suggested {explicit.genome_build} but reference-backed inference supports {inferred.genome_build}."
                        )
                        inferred.evidence = explicit.evidence + inferred.evidence
                    return inferred
                # If inference was inconclusive, retain explicit filename call but show the uncertainty.
                if explicit.method == "filename":
                    explicit.warnings.extend(inferred.warnings)
                    explicit.diagnostics["coordinate_inference"] = inferred.diagnostics
                    explicit.review_reasons.append(f"coordinate_inference_{inferred.status.lower()}")
                    return explicit
                return inferred

        if infer_coordinates and not refs_ready and explicit.status == "UNKNOWN":
            explicit.warnings.append(
                "Coordinate inference was requested but both GRCh37 and GRCh38 reference indexes were not supplied."
            )
        if validate_coordinates and not refs_ready and explicit.genome_build in {"GRCh37", "GRCh38"}:
            explicit.review_reasons.append("coordinate_validation_missing_references")
            explicit.warnings.append(
                "Coordinate validation was requested but both GRCh37 and GRCh38 reference indexes were not supplied."
            )
        return explicit


_FALLBACK_REVIEW_REASONS = {
    "UNKNOWN": "build_unknown",
    "AMBIGUOUS": "build_ambiguous",
    "ERROR": "resolver_error",
}


def _finalise_review(result: BuildDetectionResult) -> BuildDetectionResult:
    """Set requires_review deterministically; every review carries at least one reason."""
    reasons = list(dict.fromkeys(result.review_reasons))
    resolved = result.status in {"BUILD_DETECTED", "BUILD_INFERRED"} and result.genome_build in {"GRCh37", "GRCh38"}
    if not resolved and not reasons:
        reasons.append(_FALLBACK_REVIEW_REASONS.get(result.status, "unsupported_build"))
    if resolved and result.confidence not in {"HIGH", "MEDIUM"} and not reasons:
        reasons.append("low_confidence")
    result.review_reasons = reasons
    result.requires_review = bool(reasons)
    return result
