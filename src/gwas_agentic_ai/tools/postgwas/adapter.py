"""Governed CLI adapter for the authoritative deterministic post-GWAS package."""

from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from gwas_agentic_ai.tools.timeouts import GIT_TIMEOUT_SECONDS, POSTGWAS_TIMEOUT_SECONDS
from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ToolIdentityV1
from gwas_agentic_ai.contracts.build import BuildResolutionStatus
from gwas_agentic_ai.contracts.enums import GateDecision, GenomeBuild, ResultStatus
from gwas_agentic_ai.contracts.execution import ResultManifestV1
from gwas_agentic_ai.contracts.postgwas import PostGWASOperation, PostGWASResultV1
from gwas_agentic_ai.contracts.sumstats import CanonicalArtifactRole
from gwas_agentic_ai.provenance.pins import pin_status
from gwas_agentic_ai.tools.harmonisation.analysis_ready import (
    FILTERING_POLICY_ID,
    FILTERING_POLICY_VERSION,
)

from .errors import (
    PostGWASArtifactError,
    PostGWASExecutionError,
    PostGWASGateError,
    PostGWASInputError,
)
from .interface import PostGWASExecutionV1, PostGWASPort, PostGWASRequestV1
from .validation import (
    artifact_ref,
    file_uri_path,
    reference_artifacts,
    require_registered_file,
    sha256_file,
    validate_analysis_ready_lineage,
    validate_canonical_rows,
    verify_artifact,
    verify_json_contract,
)

CANONICAL_COLUMN_MAPPING = {
    "chromosome": "chr",
    "position": "pos",
    "variant_id": "snp_id",
    "effect_allele": "effect_allele",
    "other_allele": "other_allele",
    "p_value": "pvalue",
    "reference_allele": "reference_allele",
    "alternate_allele": "alternate_allele",
}
# Explicitly declared annotation mode: positional gene mapping only, VEP recorded NOT_RUN. Never a default.
POSITIONAL_ONLY = "positional_only"
VEP_ONLY_KEYS = ("precomputed_json", "executable", "cache_dir", "cache_version", "fasta")


def _git(root: Path, *args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True, text=True,
            timeout=GIT_TIMEOUT_SECONDS,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _normal_build(value: Any) -> GenomeBuild:
    try:
        return GenomeBuild(str(value))
    except ValueError as exc:
        raise PostGWASInputError(f"unsupported genome build: {value!r}") from exc


def _reference_by_id(request: PostGWASRequestV1, reference_id: str):
    matches = [item for item in request.references if item.reference_id == reference_id]
    if len(matches) != 1:
        raise PostGWASInputError(
            f"reference_id {reference_id!r} must identify exactly one checksummed reference"
        )
    return matches[0]


class AuthoritativePostGWASAdapter(PostGWASPort):
    """Validate the handoff and invoke only the allowlisted package CLI."""

    def __init__(
        self,
        *,
        implementation_root: str | Path,
        python_executable: str | Path,
        timeout_seconds: float = POSTGWAS_TIMEOUT_SECONDS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._timeout = float(timeout_seconds)
        self._root = Path(implementation_root).resolve()
        self._python = Path(python_executable).absolute()

    def _validate_gate(self, request: PostGWASRequestV1) -> GenomeBuild:
        resolution = request.build_resolution
        manifest = request.harmonisation_manifest
        if resolution.status != BuildResolutionStatus.RESOLVED or resolution.gate_decision != GateDecision.PROCEED:
            raise PostGWASGateError("post-GWAS requires a RESOLVED/PROCEED BuildResolutionV1")
        if resolution.genome_build is None or resolution.genome_build == GenomeBuild.GRCH36:
            raise PostGWASGateError("GRCh36 and unresolved builds are not supported by the governed handoff")
        if manifest.build_resolution != resolution:
            raise PostGWASGateError("harmonisation and request BuildResolutionV1 values differ")
        if (
            manifest.status != ResultStatus.SUCCEEDED
            or manifest.canonical_output is None
            or manifest.analysis_ready_output is None
        ):
            raise PostGWASGateError(
                "harmonisation did not produce an approved governed full/analysis-ready output pair"
            )
        full = manifest.canonical_output
        analysis_ready = manifest.analysis_ready_output
        if full.artifact_role != CanonicalArtifactRole.FULL_HARMONISATION:
            raise PostGWASGateError("canonical_output must be the full harmonisation artifact")
        if analysis_ready.artifact_role != CanonicalArtifactRole.ANALYSIS_READY:
            raise PostGWASGateError("post-GWAS requires an explicitly analysis-ready artifact")
        lineage = analysis_ready.analysis_ready_lineage
        if lineage is None:
            raise PostGWASGateError("analysis-ready parent/filtering lineage is absent")
        if (
            lineage.filtering_policy_id != FILTERING_POLICY_ID
            or lineage.filtering_policy_version != FILTERING_POLICY_VERSION
        ):
            raise PostGWASGateError("analysis-ready filtering policy is unsupported or inconsistent")
        if lineage.parent_full_artifact != full.data_artifact:
            raise PostGWASGateError("analysis-ready parent does not identify the supplied full artifact")
        if analysis_ready.excluded_rows or analysis_ready.review_rows:
            raise PostGWASGateError("analysis-ready artifact contains REVIEW or EXCLUDED rows")
        if analysis_ready.included_rows != analysis_ready.row_count:
            raise PostGWASGateError("analysis-ready row counts do not represent an all-included dataset")
        if (
            manifest.output_build != resolution.genome_build
            or full.genome_build != resolution.genome_build
            or analysis_ready.genome_build != resolution.genome_build
        ):
            raise PostGWASGateError("build conflicts across build, harmonisation, and canonical contracts")
        if manifest.input_artifact.sha256 != resolution.input_artifact.sha256:
            raise PostGWASGateError("harmonisation input differs from the build-resolved artifact")
        return resolution.genome_build

    def _validate_governing_artifacts(self, request: PostGWASRequestV1) -> None:
        harmonisation_path = file_uri_path(request.harmonisation_manifest_artifact.uri)
        build_path = file_uri_path(request.build_resolution_artifact.uri)
        verify_artifact(
            harmonisation_path, request.harmonisation_manifest_artifact, "harmonisation manifest"
        )
        verify_artifact(build_path, request.build_resolution_artifact, "build-resolution artifact")
        verify_json_contract(
            harmonisation_path, request.harmonisation_manifest, "harmonisation manifest"
        )
        verify_json_contract(build_path, request.build_resolution, "build-resolution contract")
        upstream_input = file_uri_path(request.harmonisation_manifest.input_artifact.uri)
        verify_artifact(
            upstream_input, request.harmonisation_manifest.input_artifact, "build-resolved source input"
        )
        full = request.harmonisation_manifest.canonical_output
        analysis_ready = request.harmonisation_manifest.analysis_ready_output
        assert full is not None and analysis_ready is not None
        verify_artifact(file_uri_path(full.data_artifact.uri), full.data_artifact, "full canonical artifact")
        verify_artifact(
            request.analysis_ready_artifact_path,
            analysis_ready.data_artifact,
            "analysis-ready canonical artifact",
        )
        validate_analysis_ready_lineage(
            full_path=file_uri_path(full.data_artifact.uri),
            analysis_ready_path=request.analysis_ready_artifact_path,
            full_contract=full,
            analysis_ready_contract=analysis_ready,
        )

    def _validated_configuration(
        self, request: PostGWASRequestV1, build: GenomeBuild
    ) -> tuple[dict[str, Any], list[str]]:
        config = json.loads(json.dumps(request.configuration))
        if _normal_build(config.get("genome_build")) != build:
            raise PostGWASGateError("post-GWAS configuration build conflicts with BuildResolutionV1")
        configured_columns = config.get("columns")
        if configured_columns is not None and configured_columns != CANONICAL_COLUMN_MAPPING:
            raise PostGWASInputError("column mapping must exactly match the Phase 2B canonical handoff")
        config["columns"] = dict(CANONICAL_COLUMN_MAPPING)

        panel = config.get("reference_panel")
        if not isinstance(panel, dict):
            raise PostGWASInputError("an explicit LD reference panel is required")
        required_panel = {"path", "genome_build", "ancestry", "source", "reference_identifier"}
        missing = sorted(required_panel - set(panel))
        if missing or any(not str(panel.get(key, "")).strip() for key in required_panel):
            raise PostGWASInputError("LD panel metadata is incomplete: " + ", ".join(missing))
        if _normal_build(panel["genome_build"]) != build:
            raise PostGWASGateError("LD-panel build conflicts with the canonical artifact")

        registered = reference_artifacts(request.references)
        panel_identity = _reference_by_id(request, str(panel["reference_identifier"]))
        if panel_identity.genome_build != build.value:
            raise PostGWASGateError("LD reference identity has a conflicting genome build")
        declared_ancestry = str(panel["ancestry"]).strip()
        identity_ancestry = str(panel_identity.metadata.get("ancestry", "")).strip()
        if not identity_ancestry or identity_ancestry != declared_ancestry:
            raise PostGWASInputError("LD ancestry must match explicit checksummed reference metadata")
        prefix = Path(str(panel["path"])).expanduser().resolve()
        for suffix in (".bed", ".bim", ".fam"):
            _, owner = require_registered_file(Path(f"{prefix}{suffix}"), registered, f"LD panel {suffix}")
            if owner.reference_id != panel_identity.reference_id:
                raise PostGWASInputError("LD files are split across reference identities")

        warnings: list[str] = []
        annotation = config.get("annotation")
        if not annotation:
            raise PostGWASInputError(
                "the Phase 2C full workflow requires an explicit VEP/precomputed-annotation configuration"
            )
        require_ref_alt = False
        if annotation:
            if not isinstance(annotation, dict) or _normal_build(annotation.get("genome_build")) != build:
                raise PostGWASGateError("annotation build conflicts with the canonical artifact")
            mode = annotation.get("mode")
            if mode is not None and mode != POSITIONAL_ONLY:
                raise PostGWASInputError(f"unsupported annotation mode: {mode!r}")
            if mode == POSITIONAL_ONLY:
                conflicting = [key for key in VEP_ONLY_KEYS if annotation.get(key)]
                if conflicting:
                    raise PostGWASInputError(
                        "positional_only annotation must not configure VEP: " + ", ".join(conflicting)
                    )
                reason = str(annotation.get("vep_not_run_reason") or "").strip()
                if not reason:
                    raise PostGWASInputError("positional_only annotation requires vep_not_run_reason")
                if not annotation.get("gene_reference"):
                    raise PostGWASInputError("positional_only annotation requires a registered gene reference")
                warnings.append(f"VEP NOT_RUN: {reason}; genes mapped positionally from lead variants only")
            elif annotation.get("precomputed_json"):
                reference_id = str(annotation.get("reference_id", "")).strip()
                if not reference_id:
                    raise PostGWASInputError("precomputed VEP input requires an explicit reference_id")
                annotation_identity = _reference_by_id(request, reference_id)
                if annotation_identity.genome_build != build.value:
                    raise PostGWASGateError("precomputed VEP identity has a conflicting build")
                require_registered_file(
                    Path(annotation["precomputed_json"]), registered, "precomputed VEP JSON"
                )
                warnings.append("VEP was not executed; approved precomputed VEP JSON was consumed")
            else:
                require_ref_alt = True
                reference_id = str(annotation.get("reference_id", "")).strip()
                if not reference_id:
                    raise PostGWASInputError("local VEP requires an explicit cache/reference identity")
                annotation_identity = _reference_by_id(request, reference_id)
                if annotation_identity.genome_build != build.value:
                    raise PostGWASGateError("VEP reference identity has a conflicting build")
                fasta = annotation.get("fasta")
                if not fasta:
                    raise PostGWASInputError("local VEP requires an explicitly registered FASTA")
                require_registered_file(Path(fasta), registered, "VEP FASTA")
                if not annotation.get("cache_dir") or not annotation.get("cache_version"):
                    raise PostGWASInputError("local VEP requires explicit cache_dir and cache_version")
                cache_dir = Path(str(annotation["cache_dir"])).expanduser().resolve()
                if not cache_dir.is_dir():
                    raise PostGWASInputError(f"local VEP cache directory is missing: {cache_dir}")
                if str(annotation_identity.metadata.get("cache_version", "")) != str(annotation["cache_version"]):
                    raise PostGWASInputError("VEP cache version conflicts with reference identity")
                registered_cache = annotation_identity.metadata.get("cache_dir")
                if not registered_cache or Path(str(registered_cache)).expanduser().resolve() != cache_dir:
                    raise PostGWASInputError("VEP cache directory conflicts with reference identity")
            gene_reference = annotation.get("gene_reference")
            if gene_reference:
                if _normal_build(annotation.get("gene_reference_build")) != build:
                    raise PostGWASGateError("gene-reference build conflicts with the canonical artifact")
                require_registered_file(Path(gene_reference), registered, "gene reference")

        row_count, _ = validate_canonical_rows(
            request.analysis_ready_artifact_path, require_ref_alt=require_ref_alt
        )
        analysis_ready = request.harmonisation_manifest.analysis_ready_output
        assert analysis_ready is not None
        if row_count != analysis_ready.row_count:
            raise PostGWASInputError("analysis-ready row count differs from CanonicalSumstatsV1")
        return config, warnings

    def _validate_native_manifest(
        self, path: Path, canonical_sha256: str
    ) -> tuple[dict[str, Any], list[ArtifactRefV1]]:
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise PostGWASArtifactError(f"cannot read native run manifest: {exc}") from exc
        inputs = manifest.get("inputs", [])
        summary = [item for item in inputs if item.get("role") == "summary_statistics"]
        if len(summary) != 1 or summary[0].get("sha256") != canonical_sha256:
            raise PostGWASArtifactError("native manifest does not bind the canonical artifact hash")
        outputs: list[ArtifactRefV1] = []
        for index, item in enumerate(manifest.get("outputs", []), start=1):
            target = Path(item.get("path", ""))
            if not target.is_file() or sha256_file(target) != item.get("sha256"):
                raise PostGWASArtifactError(f"native output checksum mismatch: {target}")
            outputs.append(
                artifact_ref(
                    target,
                    artifact_id=f"native-output-{index}",
                    role=target.name,
                )
            )
        if not outputs:
            raise PostGWASArtifactError("native manifest contains no checksummed outputs")
        return manifest, outputs

    @staticmethod
    def _plink_version(scientific_output: Path) -> str:
        """PLINK version as recorded by the clumping step that ran it (clumping/clump_manifest.json)."""
        path = scientific_output / "clumping" / "clump_manifest.json"
        try:
            version = json.loads(path.read_text(encoding="utf-8")).get("tool_versions", {}).get("plink")
        except (OSError, json.JSONDecodeError) as exc:
            raise PostGWASArtifactError(f"cannot read native clumping manifest: {exc}") from exc
        if not isinstance(version, str) or not version.strip():
            raise PostGWASArtifactError("native clumping manifest does not record the PLINK version")
        return version.strip()

    def run(self, request: PostGWASRequestV1) -> PostGWASExecutionV1:
        started = time.monotonic()
        build = self._validate_gate(request)
        self._validate_governing_artifacts(request)
        full = request.harmonisation_manifest.canonical_output
        canonical = request.harmonisation_manifest.analysis_ready_output
        assert full is not None and canonical is not None
        config, warnings = self._validated_configuration(request, build)

        output = request.output_dir.resolve()
        if output.exists() and any(output.iterdir()):
            raise PostGWASArtifactError("output directory must be absent or empty")
        output.mkdir(parents=True, exist_ok=True)
        config_path = output / "adapter_config.yaml"
        config_path.write_text(yaml.safe_dump(config, sort_keys=True), encoding="utf-8")
        scientific_output = output / "scientific"
        command = [
            str(self._python), "-m", "gwas_postgwas.cli", "run",
            str(request.analysis_ready_artifact_path.resolve()),
            "--config", str(config_path),
            "--output", str(scientific_output),
        ]
        environment = os.environ.copy()
        source = str(self._root / "src")
        environment["PYTHONPATH"] = source + (
            os.pathsep + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""
        )
        try:
            completed = subprocess.run(
                command, cwd=self._root, env=environment, text=True, capture_output=True, check=False,
                timeout=self._timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise PostGWASExecutionError(f"authoritative post-GWAS CLI timed out after {self._timeout:g} s") from exc
        if completed.returncode != 0:
            raise PostGWASExecutionError(
                f"authoritative post-GWAS CLI failed with exit code {completed.returncode}: "
                f"{completed.stderr.strip()}"
            )
        try:
            native_result = json.loads((scientific_output / "result.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise PostGWASArtifactError(f"cannot read native result.json: {exc}") from exc
        if native_result.get("status") != "COMPLETED" or native_result.get("genome_build") != build.value:
            raise PostGWASArtifactError("native result has an unexpected status or genome build")
        native_manifest_path = scientific_output / "run_manifest.json"
        native_manifest, manifest_outputs = self._validate_native_manifest(
            native_manifest_path, canonical.data_artifact.sha256
        )
        output_by_path = {file_uri_path(item.uri): item for item in manifest_outputs}
        for target in sorted(path for path in scientific_output.rglob("*") if path.is_file()):
            if target.resolve() not in output_by_path:
                output_by_path[target.resolve()] = artifact_ref(
                    target,
                    artifact_id=f"{request.analysis_id}:scientific:{target.relative_to(scientific_output)}",
                    role=f"postgwas_{target.relative_to(scientific_output)}",
                )
        outputs = list(output_by_path.values())

        commit = _git(self._root, "rev-parse", "HEAD")
        dirty = bool(_git(self._root, "status", "--porcelain"))
        integration_root = Path(__file__).resolve().parents[4]
        adapter_commit = _git(integration_root, "rev-parse", "HEAD")
        adapter_dirty = bool(_git(integration_root, "status", "--porcelain"))
        package_tool = ToolIdentityV1(
            name="gwas-postgwas",
            version="0.1.0",
            repository=str(self._root),
            git_commit=commit,
        )
        now = datetime.now(UTC)
        provenance = ProvenanceLinkV1(
            run_id=request.run_id,
            action_id=request.analysis_id,
            tool=package_tool,
            input_artifact_ids=[
                canonical.data_artifact.artifact_id,
                request.harmonisation_manifest_artifact.artifact_id,
                request.build_resolution_artifact.artifact_id,
            ],
            reference_ids=[item.reference_id for item in request.references],
            recorded_at=now,
        )

        annotation = config.get("annotation") or {}
        requested = [PostGWASOperation.PLINK_CLUMPING, PostGWASOperation.LOCUS_CONSTRUCTION]
        completed_ops = list(requested)
        positional_only = annotation.get("mode") == POSITIONAL_ONLY
        if annotation:
            if not annotation.get("precomputed_json") and not positional_only:
                requested.append(PostGWASOperation.VEP_ANNOTATION)
                completed_ops.append(PostGWASOperation.VEP_ANNOTATION)
            requested.extend(
                [PostGWASOperation.POSITIONAL_GENE_MAPPING, PostGWASOperation.DETERMINISTIC_GENE_RANKING]
            )
            if native_result.get("loci", 0):
                completed_ops.extend(
                    [PostGWASOperation.POSITIONAL_GENE_MAPPING, PostGWASOperation.DETERMINISTIC_GENE_RANKING]
                )

        by_name = {Path(file_uri_path(item.uri)).name: item for item in outputs}
        result = PostGWASResultV1(
            analysis_id=request.analysis_id,
            status=ResultStatus.SUCCEEDED,
            canonical_input=canonical.data_artifact,
            genome_build=build,
            ancestry=str(config["reference_panel"]["ancestry"]),
            operations_requested=requested,
            operations_completed=completed_ops,
            ld_reference_panel=_reference_by_id(
                request, str(config["reference_panel"]["reference_identifier"])
            ),
            annotation_references=[
                item for item in request.references
                if item.reference_id != str(config["reference_panel"]["reference_identifier"])
            ],
            loci_artifact=by_name.get("loci.tsv"),
            gene_evidence_artifact=by_name.get("gene_evidence.tsv"),
            gene_ranking_artifact=by_name.get("gene_prioritisation.tsv"),
            tools=[package_tool],
            variant_annotations_artifact=by_name.get("vep_output.json"),
            warnings=warnings + (["post-GWAS repository was dirty at execution"] if dirty else []),
            limitations=[
                "PLINK clumps are reference-panel and ancestry dependent and are not fine-mapped signals.",
                "Deterministic gene prioritisation does not establish causality.",
                *(["Positional-only mapping: no variant consequence annotation (VEP NOT_RUN); nearest and "
                   "proximity genes are positional candidates, not functional evidence."] if positional_only else []),
            ],
            provenance=provenance,
        )

        integration_payload = {
            "schema_version": "post_gwas_integration_manifest.v1",
            "run_id": request.run_id,
            "analysis_id": request.analysis_id,
            "full_canonical_artifact_sha256": full.data_artifact.sha256,
            "analysis_ready_artifact_sha256": canonical.data_artifact.sha256,
            "analysis_ready_parent_sha256": canonical.analysis_ready_lineage.parent_full_artifact.sha256,
            "filtering_policy_id": canonical.analysis_ready_lineage.filtering_policy_id,
            "filtering_policy_version": canonical.analysis_ready_lineage.filtering_policy_version,
            "harmonisation_manifest_sha256": request.harmonisation_manifest_artifact.sha256,
            "build_resolution_sha256": request.build_resolution_artifact.sha256,
            "genome_build": build.value,
            "postgwas_repository": str(self._root),
            "postgwas_git_commit": commit,
            "postgwas_git_dirty": dirty,
            "postgwas_pin_state": pin_status("gwas-postgwas", self._root),
            "adapter_repository": str(integration_root),
            "adapter_git_commit": adapter_commit,
            "adapter_git_dirty": adapter_dirty,
            "configuration_sha256": sha256_file(config_path),
            "plink_version": self._plink_version(scientific_output),
            "plink_parameters": native_manifest.get("thresholds", {}),
            "ld_reference": native_manifest.get("reference_panel"),
            "ancestry": config["reference_panel"]["ancestry"],
            "vep": native_manifest.get("vep"),
            "gene_mapping": {
                "mode": annotation.get("mode") or "vep",
                "mapped_variants": "lead" if positional_only else "clump_members_with_vep_records",
                "gene_reference": annotation.get("gene_reference"),
                "proximity_window": annotation.get("proximity_window"),
            },
            "prioritisation": "deterministic evidence-tier ordering",
            "runtime_seconds": time.monotonic() - started,
            "warnings": result.warnings,
            "outputs": [item.model_dump(mode="json") for item in outputs],
        }
        integration_path = output / "integration_manifest.json"
        integration_path.write_text(
            json.dumps(integration_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        integration_ref = artifact_ref(
            integration_path,
            artifact_id=f"{request.analysis_id}:integration-manifest",
            role="postgwas_integration_manifest",
        )
        config_ref = artifact_ref(
            config_path,
            artifact_id=f"{request.analysis_id}:configuration",
            role="postgwas_configuration",
        )
        result_manifest = ResultManifestV1(
            result_id=request.analysis_id,
            job_spec_id=request.analysis_id,
            status=ResultStatus.SUCCEEDED,
            outputs=[*outputs, integration_ref, config_ref],
            output_contracts={"post_gwas": "PostGWASResultV1"},
            tool_versions=[package_tool],
            checks_completed=[
                "build_gate", "harmonisation_gate", "governing_contract_hashes",
                "full_canonical_artifact_hash", "analysis_ready_artifact_hash",
                "analysis_ready_parent_hash", "analysis_ready_row_lineage",
                "canonical_identifier_uniqueness",
                "reference_checksums", "build_compatibility", "native_output_checksums",
            ],
            warnings=result.warnings,
            completed_at=now,
            provenance=provenance,
        )
        return PostGWASExecutionV1(result, result_manifest, integration_path)
