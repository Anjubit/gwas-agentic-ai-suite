"""Run store: every run writes ``results/<run_id>/`` with outputs, QC report, manifest and checksums.

Layout (see results/README.md)::

    results/
      index.jsonl              append-only, one line per finalized run (committed)
      <run_id>/
        outputs/               tool outputs (git-ignored: large)
        qc_report.json         QC summary: drop gate, palindrome policy, escalations (committed)
        manifest.json          provenance: run status, tool pins, environment, stage contracts (committed)
        SHA256SUMS             checksums of every file above except itself (committed)
"""

from __future__ import annotations

import hashlib
import json
import platform
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gwas_agentic_ai.provenance.pins import load_tool_pins, pin_status

_REPOSITORY = Path(__file__).resolve().parents[3]
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_CHECKSUMS = "SHA256SUMS"
_FINALIZED = ".finalized"


class RunStoreError(RuntimeError):
    """A run directory cannot be created, finalized, or verified safely."""


@dataclass(frozen=True)
class RunDirectory:
    run_id: str
    path: Path
    created_at: str

    @property
    def outputs(self) -> Path:
        return self.path / "outputs"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


class RunStore:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root is not None else _REPOSITORY / "results"

    @property
    def index_path(self) -> Path:
        return self.root / "index.jsonl"

    def create(self, run_id: str) -> RunDirectory:
        if not _RUN_ID.fullmatch(run_id):
            raise RunStoreError(f"invalid run_id {run_id!r}: use letters, digits, '.', '_' or '-'")
        path = self.root / run_id
        if path.exists():
            raise RunStoreError(f"run {run_id!r} already exists at {path}; run directories are immutable")
        (path / "outputs").mkdir(parents=True)
        return RunDirectory(run_id=run_id, path=path, created_at=datetime.now(UTC).isoformat())

    def _files(self, path: Path) -> list[Path]:
        return sorted(
            item for item in path.rglob("*")
            if item.is_file() and item.name not in {_CHECKSUMS, _FINALIZED}
        )

    def finalize(
        self,
        run: RunDirectory,
        *,
        kind: str,
        status: str,
        provenance: dict[str, Any],
        qc_report: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Write qc_report.json, manifest.json and SHA256SUMS; append the index line."""
        if (run.path / _FINALIZED).exists():
            raise RunStoreError(f"run {run.run_id!r} is already finalized")
        if qc_report is not None:
            _write_json(run.path / "qc_report.json", qc_report)
        pins = load_tool_pins()
        manifest = {
            "schema_version": "run_directory_manifest.v1",
            "run_id": run.run_id,
            "kind": kind,
            "status": status,
            "created_at": run.created_at,
            "completed_at": datetime.now(UTC).isoformat(),
            "tool_pins": {
                name: pin_status(name, (_REPOSITORY / pin["repository"]).resolve(), pins=pins) for name, pin in pins.items()
            },
            "hub": pin_status("gwas-agentic-ai", _REPOSITORY, pins={}),
            "environment": {"python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine()},
            "provenance": provenance,
        }
        _write_json(run.path / "manifest.json", manifest)
        files = self._files(run.path)
        sums = {item.relative_to(run.path).as_posix(): _sha256(item) for item in files}
        (run.path / _CHECKSUMS).write_text(
            "".join(f"{digest}  {relative}\n" for relative, digest in sums.items()), encoding="utf-8"
        )
        entry = {
            "run_id": run.run_id,
            "kind": kind,
            "status": status,
            "created_at": run.created_at,
            "completed_at": manifest["completed_at"],
            "path": run.run_id,
            "files": len(files),
            "total_bytes": sum(item.stat().st_size for item in files),
            "manifest_sha256": sums["manifest.json"],
            "sha256sums_sha256": _sha256(run.path / _CHECKSUMS),
        }
        self.root.mkdir(parents=True, exist_ok=True)
        with self.index_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
        (run.path / _FINALIZED).write_text(manifest["completed_at"] + "\n", encoding="utf-8")
        return entry

    def read_index(self) -> list[dict[str, Any]]:
        if not self.index_path.exists():
            return []
        return [json.loads(line) for line in self.index_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def verify(self, run_id: str) -> list[str]:
        """Return the relative paths whose bytes no longer match SHA256SUMS (empty = intact)."""
        path = self.root / run_id
        recorded = {}
        for line in (path / _CHECKSUMS).read_text(encoding="utf-8").splitlines():
            digest, relative = line.split("  ", 1)
            recorded[relative] = digest
        present = {item.relative_to(path).as_posix() for item in self._files(path)}
        changed = [relative for relative, digest in recorded.items()
                   if relative not in present or _sha256(path / relative) != digest]
        return sorted(changed + sorted(present - set(recorded)))
