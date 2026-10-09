"""Read-only adapter for gwas-build-agent's authoritative GenomeBuildAgent."""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import subprocess
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gwas_agentic_ai.tools.timeouts import GIT_TIMEOUT_SECONDS
from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ToolIdentityV1
from gwas_agentic_ai.contracts.build import (
    BuildConfidence,
    BuildEvidenceV1,
    BuildResolutionStatus,
    BuildResolutionV1,
)
from gwas_agentic_ai.contracts.enums import GateDecision, GenomeBuild
from gwas_agentic_ai.provenance.pins import pin_status

from .errors import (
    InputMutationError,
    ResolverInputError,
    ResolverMappingError,
    ResolverUnavailableError,
)
from .interface import BuildGatePolicyV1, BuildReferenceInputV1, BuildResolverPort, BuildResolverRequestV1


_STATUS_VALUES = {"BUILD_DETECTED", "BUILD_INFERRED", "UNKNOWN", "AMBIGUOUS", "ERROR"}
_BUILD_VALUES = {"GRCh37", "GRCh38", "OTHER", "UNKNOWN", "AMBIGUOUS"}
_CONFIDENCE_VALUES = {"HIGH", "MEDIUM", "LOW", "NONE"}
_CONFLICT_METHODS = {"conflicting_explicit_evidence", "explicit_vs_coordinate_conflict"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise ResolverInputError(f"cannot hash input {path}: {exc}") from exc
    return digest.hexdigest()


def _artifact(path: Path, *, artifact_id: str, role: str) -> ArtifactRefV1:
    if not path.is_file():
        raise ResolverInputError(f"required file does not exist or is not regular: {path}")
    resolved = path.resolve()
    return ArtifactRefV1(
        artifact_id=artifact_id,
        role=role,
        uri=resolved.as_uri(),
        sha256=_sha256(resolved),
        size_bytes=resolved.stat().st_size,
    )


def _git_commit(root: Path | None) -> str | None:
    if root is None:
        return None
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _raw_value(obj: Any, name: str) -> Any:
    if not hasattr(obj, name):
        raise ResolverMappingError(f"resolver result is missing required field {name!r}")
    return getattr(obj, name)


def _as_mapping(value: Any, *, name: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ResolverMappingError(f"resolver result {name} must be a mapping")
    return dict(value)


class GenomeBuildResolverAdapter(BuildResolverPort):
    """Call the existing resolver unchanged and translate only its result vocabulary."""

    def __init__(
        self,
        *,
        agent_factory: Callable[[], Any] | None = None,
        implementation_root: str | Path | None = None,
    ) -> None:
        self._implementation_root = Path(implementation_root) if implementation_root else None
        self._agent_factory = agent_factory

    def _load_factory(self) -> Callable[[], Any]:
        if self._agent_factory is not None:
            return self._agent_factory
        try:
            module = importlib.import_module("gwas_build_agent.agent")
            factory = getattr(module, "GenomeBuildAgent")
        except (ImportError, AttributeError) as exc:
            raise ResolverUnavailableError(
                "gwas-build-agent is unavailable; install/configure the authoritative package"
            ) from exc
        return factory

    @staticmethod
    def _package_version() -> str:
        try:
            return importlib.metadata.version("gwas-build-agent")
        except importlib.metadata.PackageNotFoundError:
            try:
                return str(importlib.import_module("gwas_build_agent").__version__)
            except (ImportError, AttributeError) as exc:
                raise ResolverUnavailableError("cannot determine gwas-build-agent version") from exc

    def _tool_identity(self) -> ToolIdentityV1:
        return ToolIdentityV1(
            name="gwas-build-agent.GenomeBuildAgent",
            version=self._package_version() if self._agent_factory is None else "injected-test-double",
            repository=str(self._implementation_root.resolve()) if self._implementation_root else None,
            git_commit=_git_commit(self._implementation_root),
        )

    @staticmethod
    def _verify_reference(reference: BuildReferenceInputV1 | None) -> None:
        if reference is None:
            return
        if not reference.path.is_file():
            raise ResolverInputError(f"reference does not exist: {reference.path}")
        if reference.verify_checksum:
            if len(reference.identity.artifacts) != 1:
                raise ResolverInputError(
                    "checksum verification requires exactly one reference artifact identity"
                )
            observed = _sha256(reference.path)
            expected = reference.identity.artifacts[0].sha256
            if observed != expected:
                raise ResolverInputError(
                    f"reference checksum mismatch for {reference.identity.reference_id}"
                )

    @staticmethod
    def _confidence(raw: str) -> BuildConfidence:
        if raw not in _CONFIDENCE_VALUES:
            raise ResolverMappingError(f"unexpected resolver confidence: {raw!r}")
        return {
            "HIGH": BuildConfidence.HIGH,
            "MEDIUM": BuildConfidence.MEDIUM,
            "LOW": BuildConfidence.LOW,
            "NONE": BuildConfidence.NOT_APPLICABLE,
        }[raw]

    @staticmethod
    def _gate(
        status: BuildResolutionStatus,
        build: GenomeBuild | None,
        confidence: BuildConfidence,
        policy: BuildGatePolicyV1,
        requires_review: bool,
    ) -> GateDecision:
        if status == BuildResolutionStatus.ERROR:
            return GateDecision.STOP
        if status == BuildResolutionStatus.UNSUPPORTED:
            return GateDecision.STOP
        if status != BuildResolutionStatus.RESOLVED:
            return GateDecision.HUMAN_REVIEW
        # LOW (e.g. an unvalidated label) and any resolver review flag never proceed,
        # whatever the policy says (DL-001).
        if requires_review or confidence == BuildConfidence.LOW:
            return GateDecision.HUMAN_REVIEW
        if build in policy.supported_builds and confidence in policy.proceed_confidences:
            return GateDecision.PROCEED
        return GateDecision.HUMAN_REVIEW

    @staticmethod
    def _map_state(raw_status: str, raw_build: str, method: str) -> tuple[BuildResolutionStatus, GenomeBuild | None]:
        if raw_status not in _STATUS_VALUES:
            raise ResolverMappingError(f"unexpected resolver status: {raw_status!r}")
        if raw_build not in _BUILD_VALUES:
            raise ResolverMappingError(f"unexpected resolver build: {raw_build!r}")
        if raw_status in {"BUILD_DETECTED", "BUILD_INFERRED"}:
            if raw_build in {"GRCh37", "GRCh38"}:
                return BuildResolutionStatus.RESOLVED, GenomeBuild(raw_build)
            if raw_status == "BUILD_DETECTED" and raw_build == "OTHER":
                return BuildResolutionStatus.UNSUPPORTED, None
            raise ResolverMappingError(
                f"resolved resolver status {raw_status!r} is inconsistent with build {raw_build!r}"
            )
        if raw_status == "UNKNOWN" and raw_build == "UNKNOWN":
            return BuildResolutionStatus.UNKNOWN, None
        if raw_status == "AMBIGUOUS" and raw_build == "AMBIGUOUS":
            mapped = BuildResolutionStatus.CONFLICT if method in _CONFLICT_METHODS else BuildResolutionStatus.AMBIGUOUS
            return mapped, None
        if raw_status == "ERROR" and raw_build == "UNKNOWN":
            return BuildResolutionStatus.ERROR, None
        raise ResolverMappingError(
            f"inconsistent resolver state: status={raw_status!r}, build={raw_build!r}"
        )

    @staticmethod
    def _map_evidence(raw_evidence: Any) -> list[BuildEvidenceV1]:
        if not isinstance(raw_evidence, list):
            raise ResolverMappingError("resolver evidence must be a list")
        mapped: list[BuildEvidenceV1] = []
        for item in raw_evidence:
            source = _raw_value(item, "source")
            field = _raw_value(item, "field")
            value = _raw_value(item, "value")
            raw_build = _raw_value(item, "normalized_build")
            strength = _raw_value(item, "strength")
            details = _as_mapping(_raw_value(item, "details"), name="evidence.details")
            if raw_build not in {None, "GRCh37", "GRCh38", "OTHER"}:
                raise ResolverMappingError(f"unexpected evidence build: {raw_build!r}")
            if raw_build == "OTHER":
                details = {**details, "raw_normalized_build": "OTHER"}
            mapped.append(
                BuildEvidenceV1(
                    source=str(source),
                    field=str(field),
                    observed_value=str(value),
                    normalized_build=(GenomeBuild(raw_build) if raw_build in {"GRCh37", "GRCh38"} else None),
                    strength=str(strength),
                    details=details,
                )
            )
        return mapped

    def resolve(self, request: BuildResolverRequestV1) -> BuildResolutionV1:
        summary = request.summary_path.resolve()
        input_artifact = _artifact(
            summary,
            artifact_id=f"{request.resolution_id}:summary",
            role="summary_statistics",
        )
        metadata_artifact = None
        if request.metadata_path is not None:
            metadata_artifact = _artifact(
                request.metadata_path.resolve(),
                artifact_id=f"{request.resolution_id}:metadata",
                role="build_metadata",
            )
        self._verify_reference(request.grch37_reference)
        self._verify_reference(request.grch38_reference)

        before = {
            "summary": input_artifact.sha256,
            "metadata": metadata_artifact.sha256 if metadata_artifact else None,
        }
        started = time.perf_counter()
        agent = self._load_factory()()
        try:
            raw = agent.detect(
                summary,
                metadata_path=request.metadata_path,
                infer_coordinates=request.options.infer_coordinates,
                validate_coordinates=request.options.validate_coordinates,
                grch37_reference=(request.grch37_reference.path if request.grch37_reference else None),
                grch38_reference=(request.grch38_reference.path if request.grch38_reference else None),
                sample_size=request.options.sample_size,
                min_evaluable=request.options.min_evaluable,
                min_match_rate=request.options.min_match_rate,
                min_match_rate_difference=request.options.min_match_rate_difference,
                sample_seed=request.options.sample_seed,
                cache_dir=request.options.cache_dir,
            )
        except Exception as exc:
            raise ResolverMappingError(
                f"authoritative resolver raised {type(exc).__name__}: {exc}"
            ) from exc
        runtime_seconds = time.perf_counter() - started

        after = {
            "summary": _sha256(summary),
            "metadata": _sha256(request.metadata_path.resolve()) if request.metadata_path else None,
        }
        if before != after:
            raise InputMutationError("summary statistics or metadata changed during resolver execution")

        raw_status = _raw_value(raw, "status")
        raw_build = _raw_value(raw, "genome_build")
        raw_confidence = _raw_value(raw, "confidence")
        method = _raw_value(raw, "method")
        warnings = _raw_value(raw, "warnings")
        diagnostics = _as_mapping(_raw_value(raw, "diagnostics"), name="diagnostics")
        if not all(isinstance(value, str) for value in (raw_status, raw_build, raw_confidence, method)):
            raise ResolverMappingError("status, build, confidence, and method must be strings")
        if not isinstance(warnings, list) or not all(isinstance(item, str) for item in warnings):
            raise ResolverMappingError("resolver warnings must be a list of strings")
        requires_review = _raw_value(raw, "requires_review")
        review_reasons = _raw_value(raw, "review_reasons")
        if not isinstance(requires_review, bool):
            raise ResolverMappingError("resolver requires_review must be a boolean")
        if not isinstance(review_reasons, list) or not all(isinstance(item, str) for item in review_reasons):
            raise ResolverMappingError("resolver review_reasons must be a list of strings")
        if requires_review != bool(review_reasons):
            raise ResolverMappingError("resolver requires_review must be true exactly when review_reasons are given")
        discovered_metadata = diagnostics.get("metadata_path")
        if metadata_artifact is None and discovered_metadata is not None:
            raise ResolverMappingError(
                "resolver auto-discovered metadata; pass metadata_path explicitly so it can be hashed before execution"
            )
        if metadata_artifact is not None and discovered_metadata is not None:
            if Path(str(discovered_metadata)).resolve() != request.metadata_path.resolve():
                raise ResolverMappingError("resolver reported a different metadata path than requested")

        status, build = self._map_state(raw_status, raw_build, method)
        confidence = self._confidence(raw_confidence)
        gate = self._gate(status, build, confidence, request.gate_policy, requires_review)
        tool = self._tool_identity()
        references = [
            reference.identity
            for reference in (request.grch37_reference, request.grch38_reference)
            if reference is not None
        ]
        diagnostics = {
            **diagnostics,
            "adapter": {
                "schema_version": "build_resolver_adapter_diagnostics.v1",
                "raw_status": raw_status,
                "raw_genome_build": raw_build,
                "raw_confidence": raw_confidence,
                "requires_review": requires_review,
                "review_reasons": list(review_reasons),
                "gate_policy": request.gate_policy.model_dump(mode="json"),
                "resolver_configuration": request.options.model_dump(mode="json"),
                "runtime_seconds": runtime_seconds,
                "metadata_artifact": metadata_artifact.model_dump(mode="json") if metadata_artifact else None,
                "input_immutability_verified": True,
                "tool_pin": pin_status("gwas-build-agent", self._implementation_root),
            },
        }
        return BuildResolutionV1(
            resolution_id=request.resolution_id,
            input_artifact=input_artifact,
            status=status,
            genome_build=build,
            confidence=confidence,
            method=method,
            evidence=self._map_evidence(_raw_value(raw, "evidence")),
            references=references,
            gate_decision=gate,
            warnings=list(warnings),
            diagnostics=diagnostics,
            provenance=ProvenanceLinkV1(
                run_id=request.run_id,
                action_id=f"{request.resolution_id}:resolve",
                tool=tool,
                input_artifact_ids=[input_artifact.artifact_id]
                + ([metadata_artifact.artifact_id] if metadata_artifact else []),
                reference_ids=[reference.reference_id for reference in references],
                recorded_at=datetime.now(UTC),
            ),
        )
