"""Governed subprocess adapter for the authoritative deterministic harmoniser."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from gwas_agentic_ai.tools.timeouts import GIT_TIMEOUT_SECONDS, HARMONISER_TIMEOUT_SECONDS
from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ToolIdentityV1
from gwas_agentic_ai.contracts.build import BuildResolutionStatus
from gwas_agentic_ai.contracts.enums import EffectMeasure, GateDecision, GenomeBuild, ResultStatus
from gwas_agentic_ai.contracts.harmonisation import (
    HarmonisationManifestV1,
    TransformationKind,
    TransformationSummaryV1,
)
from gwas_agentic_ai.contracts.sumstats import (
    AnalysisReadyLineageV1,
    CanonicalArtifactRole,
    CanonicalSumstatsV1,
)
from gwas_agentic_ai.provenance.pins import pin_status

from .errors import (
    HarmonisationArtifactError,
    HarmonisationEscalationError,
    HarmonisationExecutionError,
    HarmonisationGateError,
    HarmonisationInputError,
)
from .analysis_ready import (
    FILTERING_POLICY_ID,
    FILTERING_POLICY_VERSION,
    row_disposition,
    write_analysis_ready_artifact,
)
from .interface import HarmonisationPort, HarmonisationRequestV1
from .validation import (
    artifact_ref,
    leaked_reference_mismatches,
    read_drop_gate,
    read_sample_size_source,
    read_qc_gate,
    sha256_file,
    verify_reference_registry,
)


def _git_value(root: Path, *args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True, text=True,
            timeout=GIT_TIMEOUT_SECONDS,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _resolution_sha256(request: HarmonisationRequestV1) -> str:
    payload = request.build_resolution.model_dump_json(exclude_none=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    opener: Any = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rt", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            if reader.fieldnames is None:
                raise HarmonisationArtifactError(f"output has no header: {path}")
            return list(reader.fieldnames), list(reader)
    except (OSError, csv.Error) as exc:
        raise HarmonisationArtifactError(f"cannot read output {path}: {exc}") from exc


def _effect_measure(rows: list[dict[str, str]]) -> EffectMeasure:
    has_beta = any(row.get("beta", "NA") not in {"", "NA"} for row in rows)
    has_or = any(row.get("odds_ratio", "NA") not in {"", "NA"} for row in rows)
    if has_beta and has_or:
        return EffectMeasure.BOTH_REPORTED
    if has_beta:
        return EffectMeasure.BETA
    if has_or:
        return EffectMeasure.ODDS_RATIO
    return EffectMeasure.NOT_REPORTED


def _row_counts(rows: list[dict[str, str]]) -> tuple[int, int, int]:
    included = excluded = review = 0
    for row in rows:
        has_review = (
            row.get("review_buckets", "NA") not in {"", "NA"}
            or row.get("dbsnp_review_status", "none") not in {"", "NA", "none"}
        )
        if has_review:
            review += 1
        elif row.get("qc_passes_filter", "false").lower() != "true":
            excluded += 1
        else:
            included += 1
    return included, excluded, review


def _transformations(rows: list[dict[str, str]]) -> list[TransformationSummaryV1]:
    swaps = sum(row.get("allele_transformation") == "ALLELE_SWAP" for row in rows)
    complements = sum(row.get("allele_transformation") == "STRAND_COMPLEMENT" for row in rows)
    combined = sum(row.get("allele_transformation") == "SWAP_AND_COMPLEMENT" for row in rows)
    oriented = swaps + combined
    return [
        TransformationSummaryV1(
            transformation=TransformationKind.ALLELE_SWAP,
            rows_considered=len(rows),
            rows_changed=swaps,
            rows_failed=0,
        ),
        TransformationSummaryV1(
            transformation=TransformationKind.STRAND_COMPLEMENT,
            rows_considered=len(rows),
            rows_changed=complements,
            rows_failed=0,
        ),
        TransformationSummaryV1(
            transformation=TransformationKind.SWAP_AND_COMPLEMENT,
            rows_considered=len(rows),
            rows_changed=combined,
            rows_failed=0,
        ),
        TransformationSummaryV1(
            transformation=TransformationKind.BETA_SIGN_FLIP,
            rows_considered=len(rows),
            rows_changed=sum(
                row.get("beta", "NA") not in {"", "NA"}
                and row.get("allele_transformation") in {"ALLELE_SWAP", "SWAP_AND_COMPLEMENT"}
                for row in rows
            ),
            rows_failed=0,
        ),
        TransformationSummaryV1(
            transformation=TransformationKind.ODDS_RATIO_INVERSION,
            rows_considered=len(rows),
            rows_changed=sum(
                row.get("odds_ratio", "NA") not in {"", "NA"}
                and row.get("allele_transformation") in {"ALLELE_SWAP", "SWAP_AND_COMPLEMENT"}
                for row in rows
            ),
            rows_failed=0,
        ),
        TransformationSummaryV1(
            transformation=TransformationKind.EAF_INVERSION,
            rows_considered=len(rows),
            rows_changed=sum(
                row.get("effect_allele_frequency", "NA") not in {"", "NA"}
                and row.get("allele_transformation") in {"ALLELE_SWAP", "SWAP_AND_COMPLEMENT"}
                for row in rows
            ),
            rows_failed=0,
        ),
    ]


_PVALUE_SCALES = {"raw", "neglog10"}
# run_canonical_grch37.py exit code for a structured escalation (<prefix>.escalation.json).
_ESCALATION_EXIT_CODE = 3


def _require_declared_pvalue_scale(mapping_path: Path) -> str:
    """The p-value scale must be declared in the mapping, never inferred from a column name (audit C3)."""
    try:
        mapping = yaml.safe_load(mapping_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise HarmonisationInputError(f"cannot read mapping {mapping_path}: {exc}") from exc
    scale = mapping.get("pvalue_scale") if isinstance(mapping, dict) else None
    if scale not in _PVALUE_SCALES:
        raise HarmonisationInputError(
            f"mapping {mapping_path} must declare pvalue_scale as one of {sorted(_PVALUE_SCALES)}; got {scale!r}"
        )
    return scale


class AuthoritativeHarmonisationAdapter(HarmonisationPort):
    def __init__(
        self,
        *,
        implementation_root: str | Path,
        python_executable: str | Path,
        timeout_seconds: float = HARMONISER_TIMEOUT_SECONDS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._timeout = float(timeout_seconds)
        self._root = Path(implementation_root).resolve()
        # absolute(), not resolve(): a venv's bin/python is a symlink, and following it
        # would run the base interpreter without the venv's site-packages.
        self._python = Path(python_executable).absolute()

    def _validate_gate(self, request: HarmonisationRequestV1) -> None:
        resolution = request.build_resolution
        if (
            resolution.status != BuildResolutionStatus.RESOLVED
            or resolution.gate_decision != GateDecision.PROCEED
            or resolution.genome_build != GenomeBuild.GRCH37
        ):
            raise HarmonisationGateError(
                "current harmoniser is validated only for an approved GRCh37 BuildResolutionV1"
            )

    def harmonise(self, request: HarmonisationRequestV1) -> HarmonisationManifestV1:
        self._validate_gate(request)
        input_artifact = artifact_ref(
            request.input_path,
            artifact_id=f"{request.harmonisation_id}:input",
            role="summary_statistics",
        )
        if input_artifact.sha256 != request.build_resolution.input_artifact.sha256:
            raise HarmonisationGateError(
                "BuildResolutionV1 was produced for a different input artifact"
            )
        for path, role in (
            (request.mapping_path, "schema_mapping"),
            (request.study_config_path, "study_configuration"),
            (request.qc_profile_path, "qc_profile"),
            (request.reference_bundle_path, "reference_bundle"),
        ):
            artifact_ref(path, artifact_id=f"{request.harmonisation_id}:{role}", role=role)
        _require_declared_pvalue_scale(request.mapping_path)
        verify_reference_registry(
            request.reference_bundle_path, request.references, include_af=request.palindrome_eaf_rule
        )
        output_dir = request.output_dir.resolve()
        if output_dir.exists() and any(output_dir.iterdir()):
            raise HarmonisationArtifactError("output directory must be absent or empty")
        output_dir.mkdir(parents=True, exist_ok=True)
        resolution_hash = _resolution_sha256(request)
        command = [
            str(self._python),
            str(self._root / "scripts" / "run_canonical_grch37.py"),
            "--input", str(request.input_path.resolve()),
            "--mapping", str(request.mapping_path.resolve()),
            "--study-config", str(request.study_config_path.resolve()),
            "--qc-profile", str(request.qc_profile_path.resolve()),
            "--reference-bundle", str(request.reference_bundle_path.resolve()),
            "--legacy-root", str(self._root / "src"),
            "--outdir", str(output_dir),
            "--output-prefix", request.output_prefix,
            "--approved-input-build", "GRCh37",
            "--build-resolution-sha256", resolution_hash,
            "--palindrome-eaf-rule", "on" if request.palindrome_eaf_rule else "off",
        ]
        input_hash_before = sha256_file(request.input_path)
        started = time.perf_counter()
        try:
            result = subprocess.run(command, cwd=self._root, capture_output=True, text=True, timeout=self._timeout)
        except subprocess.TimeoutExpired as exc:
            raise HarmonisationExecutionError(f"harmoniser timed out after {self._timeout:g} s") from exc
        runtime = time.perf_counter() - started
        if result.returncode == _ESCALATION_EXIT_CODE:
            escalation_path = output_dir / f"{request.output_prefix}.escalation.json"
            try:
                escalation = json.loads(escalation_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise HarmonisationExecutionError(
                    f"harmoniser signalled an escalation but {escalation_path} is unreadable: {exc}"
                ) from exc
            raise HarmonisationEscalationError(
                f"harmoniser escalated for human review: {escalation.get('code', 'UNSPECIFIED')}",
                escalation,
            )
        if result.returncode != 0:
            raise HarmonisationExecutionError(
                f"harmoniser failed with exit code {result.returncode}: {result.stderr[-2000:]}"
            )
        if sha256_file(request.input_path) != input_hash_before:
            raise HarmonisationArtifactError("harmoniser modified its input artifact")
        output_path = output_dir / f"{request.output_prefix}.harmonized.tsv.gz"
        output_artifact = artifact_ref(
            output_path,
            artifact_id=f"{request.harmonisation_id}:canonical",
            role="canonical_harmonised_sumstats",
        )
        columns, rows = _read_rows(output_path)
        if sha256_file(output_path) != output_artifact.sha256:
            raise HarmonisationArtifactError("canonical output changed during validation")
        required_columns = {
            "source_row_id", "original_identifier", "snp_id", "canonical_rsid",
            "chr", "pos", "effect_allele", "other_allele", "reference_allele",
            "alternate_allele", "beta", "odds_ratio", "effect_allele_frequency",
            "gwaslab_status_after_ref", "gwaslab_status_after_flip", "qc_passes_filter",
            "reference_alignment_status",
        }
        missing = sorted(required_columns - set(columns))
        if missing:
            raise HarmonisationArtifactError(f"canonical output is missing fields: {missing}")
        row_ids = [row["source_row_id"] for row in rows]
        if not all(row_ids) or len(row_ids) != len(set(row_ids)):
            raise HarmonisationArtifactError("canonical output source_row_id is missing or duplicated")
        # DL-005: zero reference-mismatch rows may reach the analysis-ready output; mismatch
        # rows the harmoniser already excluded (with a logged reason) do not block the handoff.
        mismatch_rows = leaked_reference_mismatches(rows)
        if mismatch_rows:
            raise HarmonisationArtifactError(
                "reference mismatch in analysis-ready canonical rows; refusing scientific handoff for rows: "
                + ", ".join(mismatch_rows[:10])
            )
        included, excluded, review = _row_counts(rows)
        now = datetime.now(UTC)
        commit = _git_value(self._root, "rev-parse", "HEAD")
        dirty = bool(_git_value(self._root, "status", "--porcelain"))
        tool = ToolIdentityV1(
            name="gwas-harmonization-main.run_canonical_grch37",
            version="0.1.0",
            repository=str(self._root),
            git_commit=commit,
        )
        provenance = ProvenanceLinkV1(
            run_id=request.run_id,
            action_id=request.harmonisation_id,
            tool=tool,
            input_artifact_ids=[input_artifact.artifact_id, request.build_resolution.input_artifact.artifact_id],
            reference_ids=[reference.reference_id for reference in request.references],
            recorded_at=now,
        )
        canonical = CanonicalSumstatsV1(
            dataset_id=request.harmonisation_id,
            artifact_role=CanonicalArtifactRole.FULL_HARMONISATION,
            data_artifact=output_artifact,
            format="tsv.gz",
            row_count=len(rows),
            columns=columns,
            genome_build=GenomeBuild.GRCH37,
            effect_measure=_effect_measure(rows),
            source_artifacts=[input_artifact],
            included_rows=included,
            excluded_rows=excluded,
            review_rows=review,
            provenance=provenance,
        )
        authoritative_filtered_path = output_dir / f"{request.output_prefix}.filtered.tsv.gz"
        filtered_columns, filtered_rows = _read_rows(authoritative_filtered_path)
        expected_ready_rows = [row for row in rows if row_disposition(row) == "PASS"]
        if filtered_columns != columns or filtered_rows != expected_ready_rows:
            raise HarmonisationArtifactError(
                "authoritative filtered output is not the exact ordered approved subset of the full artifact"
            )
        analysis_ready_path = output_dir / f"{request.output_prefix}.analysis_ready.tsv.gz"
        ready_count, derived_excluded, derived_review = write_analysis_ready_artifact(
            output_path=analysis_ready_path,
            columns=columns,
            full_rows=rows,
        )
        if (ready_count, derived_excluded, derived_review) != (included, excluded, review):
            raise HarmonisationArtifactError(
                "analysis-ready filtering counts conflict with the full canonical artifact"
            )
        analysis_columns, analysis_rows = _read_rows(analysis_ready_path)
        if analysis_columns != columns or len(analysis_rows) != ready_count:
            raise HarmonisationArtifactError("analysis-ready artifact failed write/reload validation")
        if any(_row_counts([row]) != (1, 0, 0) for row in analysis_rows):
            raise HarmonisationArtifactError("analysis-ready artifact contains REVIEW or EXCLUDED rows")
        full_row_ids = {row["source_row_id"] for row in rows}
        ready_row_ids = [row["source_row_id"] for row in analysis_rows]
        if (
            not all(ready_row_ids)
            or len(ready_row_ids) != len(set(ready_row_ids))
            or not set(ready_row_ids).issubset(full_row_ids)
        ):
            raise HarmonisationArtifactError("analysis-ready source_row_id lineage is invalid")
        analysis_artifact = artifact_ref(
            analysis_ready_path,
            artifact_id=f"{request.harmonisation_id}:analysis-ready",
            role="analysis_ready_canonical_sumstats",
        )
        analysis_ready = CanonicalSumstatsV1(
            dataset_id=f"{request.harmonisation_id}:analysis-ready",
            artifact_role=CanonicalArtifactRole.ANALYSIS_READY,
            data_artifact=analysis_artifact,
            format="tsv.gz",
            row_count=ready_count,
            columns=analysis_columns,
            genome_build=GenomeBuild.GRCH37,
            effect_measure=_effect_measure(analysis_rows),
            source_artifacts=[output_artifact],
            included_rows=ready_count,
            excluded_rows=0,
            review_rows=0,
            analysis_ready_lineage=AnalysisReadyLineageV1(
                parent_full_artifact=output_artifact,
                filtering_policy_id=FILTERING_POLICY_ID,
                filtering_policy_version=FILTERING_POLICY_VERSION,
                input_row_count=len(rows),
                analysis_ready_row_count=ready_count,
                excluded_row_count=excluded,
                review_row_count=review,
            ),
            provenance=provenance,
        )
        warnings = [
            "GRCh38 output is derived and has not been independently reference-revalidated.",
            "Palindromic, duplicate, and multiallelic-style rows require review and are excluded from the filtered artifact.",
            f"runtime_seconds={runtime:.6f}",
            f"build_resolution_sha256={resolution_hash}",
        ]
        if dirty:
            warnings.append("harmoniser_git_dirty=true")
        warnings.append(
            "tool_pin=" + json.dumps(pin_status("gwas-harmonization-main", self._root), sort_keys=True)
        )
        # DL-003: surface the harmoniser's excluded-variant gate on the integration manifest.
        drop_gate = read_drop_gate(output_dir / f"{request.output_prefix}.qc_metrics.json")
        warnings.append(
            "drop_gate="
            + json.dumps(
                {key: drop_gate.get(key) for key in (
                    "requires_review", "excluded_fraction", "max_excluded_fraction",
                    "excluded_by_reason", "palindromic_quarantined_rows",
                )},
                sort_keys=True,
            )
        )
        if drop_gate["requires_review"]:
            warnings.append("drop_gate_requires_review=true")
        mismatch_gate = read_qc_gate(output_dir / f"{request.output_prefix}.qc_metrics.json", "reference_mismatch_gate")
        warnings.append("reference_mismatch_gate=" + json.dumps(mismatch_gate, sort_keys=True))
        if mismatch_gate["requires_review"]:
            warnings.append("reference_mismatch_gate_requires_review=true")
        sample_size_source = read_sample_size_source(output_dir / f"{request.output_prefix}.qc_metrics.json")
        return HarmonisationManifestV1(
            harmonisation_id=request.harmonisation_id,
            status=ResultStatus.SUCCEEDED,
            input_artifact=input_artifact,
            build_resolution=request.build_resolution,
            input_build=GenomeBuild.GRCH37,
            output_build=GenomeBuild.GRCH37,
            canonical_output=canonical,
            analysis_ready_output=analysis_ready,
            transformations=_transformations(rows),
            references=request.references,
            tool=tool,
            warnings=warnings,
            run_flags={"palindrome_eaf_rule": request.palindrome_eaf_rule, "sample_size_source": sample_size_source},
            provenance=provenance,
        )
