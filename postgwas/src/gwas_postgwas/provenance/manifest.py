"""Structured run provenance."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from gwas_postgwas import __version__


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class RunManifest:
    run_id: str
    command: list[str]
    configuration: dict[str, Any]
    inputs: list[dict[str, Any]] = field(default_factory=list)
    tool_versions: dict[str, str] = field(default_factory=dict)
    genome_builds: dict[str, str] = field(default_factory=dict)
    reference_panel: dict[str, Any] | None = None
    vep: dict[str, Any] | None = None
    thresholds: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    outputs: list[dict[str, Any]] = field(default_factory=list)
    package_version: str = __version__
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def add_input(self, path: str | Path, role: str) -> None:
        target = Path(path)
        self.inputs.append(
            {
                "role": role,
                "path": str(target.resolve()),
                "sha256": sha256_file(target),
                "size_bytes": target.stat().st_size,
            }
        )

    def add_outputs(self, paths: Iterable[str | Path]) -> None:
        for path in paths:
            target = Path(path)
            record: dict[str, Any] = {"path": str(target.resolve())}
            if target.is_file():
                record.update({"sha256": sha256_file(target), "size_bytes": target.stat().st_size})
            self.outputs.append(record)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def write(self, path: str | Path) -> Path:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return output
