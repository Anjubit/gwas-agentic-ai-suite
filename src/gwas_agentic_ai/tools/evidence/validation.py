"""Artifact, target-lineage, and identifier validation for evidence retrieval."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from gwas_agentic_ai.contracts.base import ArtifactRefV1
from gwas_agentic_ai.contracts.evidence import EvidenceRequestV1, EvidenceTargetType
from gwas_agentic_ai.tools.postgwas.validation import file_uri_path, sha256_file

from .errors import EvidenceInputError


def artifact_ref(path: Path, *, artifact_id: str, role: str) -> ArtifactRefV1:
    target = path.resolve()
    if not target.is_file():
        raise EvidenceInputError(f"expected evidence artifact is missing: {target}")
    return ArtifactRefV1(
        artifact_id=artifact_id,
        role=role,
        uri=target.as_uri(),
        sha256=sha256_file(target),
        size_bytes=target.stat().st_size,
    )


def verify_artifact(path: Path, expected: ArtifactRefV1, role: str) -> None:
    target = path.resolve()
    if not target.is_file():
        raise EvidenceInputError(f"{role} is missing: {target}")
    if file_uri_path(expected.uri) != target:
        raise EvidenceInputError(f"{role} URI does not identify the supplied path")
    if sha256_file(target) != expected.sha256:
        raise EvidenceInputError(f"{role} SHA256 mismatch")
    if expected.size_bytes is not None and target.stat().st_size != expected.size_bytes:
        raise EvidenceInputError(f"{role} byte-size mismatch")


def verify_json_contract(path: Path, expected: Any, role: str) -> None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceInputError(f"cannot read {role}: {exc}") from exc
    if payload != expected.model_dump(mode="json", exclude_none=False):
        raise EvidenceInputError(f"serialized {role} does not match the supplied contract")


def _postgwas_artifacts(request: EvidenceRequestV1) -> list[ArtifactRefV1]:
    result = request.postgwas_result
    artifacts = [
        result.loci_artifact,
        result.variant_annotations_artifact,
        result.gene_evidence_artifact,
        result.gene_ranking_artifact,
    ]
    return [item for item in artifacts if item is not None]


def _tsv_has_value(path: Path, field: str, value: str) -> bool:
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            if not reader.fieldnames or field not in reader.fieldnames:
                raise EvidenceInputError(f"target source artifact lacks field {field!r}")
            return any(str(row.get(field, "")).strip() == value for row in reader)
    except (OSError, csv.Error) as exc:
        raise EvidenceInputError(f"cannot inspect target source artifact: {exc}") from exc


def _json_contains_field(value: Any, field: str, target: str) -> bool:
    if isinstance(value, dict):
        if field in value and str(value[field]).strip() == target:
            return True
        return any(_json_contains_field(item, field, target) for item in value.values())
    if isinstance(value, list):
        return any(_json_contains_field(item, field, target) for item in value)
    return False


def verify_target_lineage(request: EvidenceRequestV1) -> None:
    allowed = _postgwas_artifacts(request)
    for target in request.targets:
        if target.target_type == EvidenceTargetType.PHENOTYPE:
            continue
        assert target.source_artifact is not None and target.source_field is not None
        if target.source_artifact not in allowed:
            raise EvidenceInputError(
                f"target {target.target_id!r} is not bound to a PostGWASResultV1 output"
            )
        path = file_uri_path(target.source_artifact.uri)
        verify_artifact(path, target.source_artifact, f"target source {target.target_id}")
        if path.suffix.lower() in {".tsv", ".txt"}:
            found = _tsv_has_value(path, target.source_field, target.target_identifier)
        elif path.suffix.lower() == ".json":
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise EvidenceInputError(f"cannot inspect JSON target source: {exc}") from exc
            found = _json_contains_field(payload, target.source_field, target.target_identifier)
        else:
            raise EvidenceInputError("target source must be a governed TSV or JSON artifact")
        if not found:
            raise EvidenceInputError(
                f"target identifier {target.target_identifier!r} is absent from its source artifact"
            )
