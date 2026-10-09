"""Run store: every run writes results/<run_id>/ with outputs, QC report, manifest and checksums."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from gwas_agentic_ai.provenance.run_store import RunStore, RunStoreError

ROOT = Path(__file__).resolve().parents[2]


def _finalize(store: RunStore, run_id: str, payload: bytes = b"data") -> dict:
    run = store.create(run_id)
    (run.outputs / "harmonisation").mkdir()
    (run.outputs / "harmonisation" / "canonical.tsv.gz").write_bytes(payload)
    return store.finalize(run, kind="harmonisation", status="COMPLETED",
                          provenance={"note": "test"}, qc_report={"drop_gate": {"requires_review": False}})


def test_create_makes_an_isolated_run_directory(tmp_path):
    store = RunStore(tmp_path / "results")
    run = store.create("run-001")
    assert run.path == tmp_path / "results" / "run-001"
    assert run.outputs == run.path / "outputs" and run.outputs.is_dir()
    with pytest.raises(RunStoreError, match="already exists"):
        store.create("run-001")
    with pytest.raises(RunStoreError, match="run_id"):
        store.create("../escape")


def test_finalize_writes_manifest_qc_report_and_checksums(tmp_path):
    store = RunStore(tmp_path / "results")
    entry = _finalize(store, "run-001")
    run_dir = tmp_path / "results" / "run-001"
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["run_id"] == "run-001" and manifest["status"] == "COMPLETED"
    assert manifest["provenance"] == {"note": "test"}
    assert set(manifest["tool_pins"]) == {"gwas-build-agent", "gwas-harmonization-main", "gwas-postgwas", "literature-evidence-agent-ollama"}
    assert {"python", "platform"} <= set(manifest["environment"])
    assert json.loads((run_dir / "qc_report.json").read_text()) == {"drop_gate": {"requires_review": False}}
    sums = dict(reversed(line.split("  ", 1)) for line in (run_dir / "SHA256SUMS").read_text().splitlines())
    assert set(sums) == {"manifest.json", "qc_report.json", "outputs/harmonisation/canonical.tsv.gz"}
    for relative, digest in sums.items():
        assert hashlib.sha256((run_dir / relative).read_bytes()).hexdigest() == digest
    assert entry["manifest_sha256"] == sums["manifest.json"]
    assert entry["files"] == 3


def test_index_is_append_only_and_committed_format(tmp_path):
    store = RunStore(tmp_path / "results")
    _finalize(store, "run-001")
    _finalize(store, "run-002")
    lines = (tmp_path / "results" / "index.jsonl").read_text().splitlines()
    assert [json.loads(line)["run_id"] for line in lines] == ["run-001", "run-002"]
    assert [entry["run_id"] for entry in store.read_index()] == ["run-001", "run-002"]


def test_verify_detects_changed_outputs(tmp_path):
    store = RunStore(tmp_path / "results")
    _finalize(store, "run-001")
    assert store.verify("run-001") == []
    (tmp_path / "results" / "run-001" / "outputs" / "harmonisation" / "canonical.tsv.gz").write_bytes(b"changed")
    assert store.verify("run-001") == ["outputs/harmonisation/canonical.tsv.gz"]


def test_a_run_cannot_be_finalized_twice(tmp_path):
    store = RunStore(tmp_path / "results")
    run = store.create("run-001")
    store.finalize(run, kind="build", status="COMPLETED", provenance={})
    with pytest.raises(RunStoreError, match="finalized"):
        store.finalize(run, kind="build", status="COMPLETED", provenance={})


@pytest.mark.parametrize(
    ("path", "ignored"),
    [
        ("results/run-x/outputs/harmonisation/canonical.tsv.gz", True),
        ("results/run-x/outputs/large.parquet", True),
        ("results/index.jsonl", False),
        ("results/README.md", False),
        ("results/run-x/manifest.json", False),
        ("results/run-x/qc_report.json", False),
        ("results/run-x/SHA256SUMS", False),
        ("benchmarks/other/results/x.tsv", True),
    ],
)
def test_gitignore_keeps_large_outputs_out_and_the_index_in(path, ignored):
    result = subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=ROOT)
    assert (result.returncode == 0) is ignored


def test_default_store_is_the_repository_results_directory():
    assert RunStore().root == ROOT / "results"
