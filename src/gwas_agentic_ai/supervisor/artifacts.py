"""Artifact identity: every artifact the Supervisor reads is re-hashed first (fail closed)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar
from urllib.parse import unquote, urlparse

from pydantic import BaseModel, ValidationError

from gwas_agentic_ai.contracts.base import ArtifactRefV1

from .errors import SupervisorIntegrityError
from .hashing import file_sha256

ModelT = TypeVar("ModelT", bound=BaseModel)


def file_uri_path(uri: str) -> Path:
    parsed = urlparse(uri)
    if parsed.scheme != "file" or parsed.netloc not in {"", "localhost"}:
        raise SupervisorIntegrityError(f"artifacts must be local file URIs: {uri!r}")
    return Path(unquote(parsed.path)).resolve()


def artifact_ref(path: Path, *, artifact_id: str, role: str) -> ArtifactRefV1:
    target = path.resolve()
    if not target.is_file():
        raise SupervisorIntegrityError(f"expected artifact is missing: {target}")
    return ArtifactRefV1(
        artifact_id=artifact_id,
        role=role,
        uri=target.as_uri(),
        sha256=file_sha256(target),
        size_bytes=target.stat().st_size,
    )


def verify_artifact(ref: ArtifactRefV1) -> Path:
    """Return the artifact path after proving its bytes match the recorded identity."""
    path = file_uri_path(ref.uri)
    if not path.is_file():
        raise SupervisorIntegrityError(f"artifact {ref.artifact_id!r} is missing: {path}")
    if ref.size_bytes is not None and path.stat().st_size != ref.size_bytes:
        raise SupervisorIntegrityError(f"artifact {ref.artifact_id!r} byte-size mismatch")
    if file_sha256(path) != ref.sha256:
        raise SupervisorIntegrityError(f"artifact {ref.artifact_id!r} SHA256 mismatch")
    return path


def write_contract(model: BaseModel, path: Path, *, artifact_id: str, role: str) -> ArtifactRefV1:
    """Write a contract, reload and re-validate it, then return its checksummed identity."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(model.model_dump_json(indent=2), encoding="utf-8")
    reloaded = type(model).model_validate_json(path.read_text(encoding="utf-8"))
    if reloaded != model:
        raise SupervisorIntegrityError(f"written contract differs after reload: {path}")
    return artifact_ref(path, artifact_id=artifact_id, role=role)


def load_contract(ref: ArtifactRefV1, model: type[ModelT]) -> ModelT:
    path = verify_artifact(ref)
    try:
        return model.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        raise SupervisorIntegrityError(f"artifact {ref.artifact_id!r} is not a valid {model.__name__}: {exc}") from exc
