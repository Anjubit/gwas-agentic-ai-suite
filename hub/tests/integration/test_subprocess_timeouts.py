"""Bounded subprocess behaviour of every external-tool adapter (cross-cutting infrastructure)."""

from __future__ import annotations

import subprocess
import sys

import pytest

from gwas_agentic_ai.provenance import pins
from gwas_agentic_ai.tools.evidence import AuthoritativeEvidenceAdapter, EvidenceExecutionError
from gwas_agentic_ai.tools.harmonisation import AuthoritativeHarmonisationAdapter
from gwas_agentic_ai.tools.harmonisation.errors import HarmonisationExecutionError
from gwas_agentic_ai.tools.postgwas.adapter import AuthoritativePostGWASAdapter
from gwas_agentic_ai.tools.postgwas.errors import PostGWASExecutionError
from gwas_agentic_ai.tools.timeouts import (
    EVIDENCE_TIMEOUT_SECONDS,
    GIT_TIMEOUT_SECONDS,
    HARMONISER_TIMEOUT_SECONDS,
    POSTGWAS_TIMEOUT_SECONDS,
)
from tests.evidence_helpers import make_evidence_request, make_fake_litagent
from tests.integration.harmonisation.test_fail_closed import _grch37_request
from tests.postgwas_helpers import make_request

SLEEP = "import time\ntime.sleep(30)\n"


@pytest.mark.parametrize("cls", [AuthoritativeHarmonisationAdapter, AuthoritativePostGWASAdapter,
                                 AuthoritativeEvidenceAdapter])
def test_timeouts_must_be_positive(cls, tmp_path):
    with pytest.raises(ValueError):
        cls(implementation_root=tmp_path, python_executable=sys.executable, timeout_seconds=0)


def test_defaults_are_bounded():
    assert 0 < GIT_TIMEOUT_SECONDS < EVIDENCE_TIMEOUT_SECONDS < POSTGWAS_TIMEOUT_SECONDS < HARMONISER_TIMEOUT_SECONDS


def test_harmoniser_timeout_is_a_typed_execution_error(tmp_path, monkeypatch):
    from gwas_agentic_ai.tools.harmonisation import adapter as adapter_module

    root = tmp_path / "harmoniser"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "run_canonical_grch37.py").write_text(SLEEP, encoding="utf-8")
    monkeypatch.setattr(adapter_module, "verify_reference_registry", lambda *_args, **_kwargs: None)
    request = _grch37_request(tmp_path, "pvalue: P\npvalue_scale: raw\n")
    adapter = AuthoritativeHarmonisationAdapter(implementation_root=root, python_executable=sys.executable,
                                                timeout_seconds=0.5)
    with pytest.raises(HarmonisationExecutionError, match="timed out after 0.5 s"):
        adapter.harmonise(request)


def test_postgwas_timeout_is_a_typed_execution_error(tmp_path):
    root = tmp_path / "postgwas"
    package = root / "src" / "gwas_postgwas"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "cli.py").write_text(SLEEP, encoding="utf-8")
    request = make_request(tmp_path)
    adapter = AuthoritativePostGWASAdapter(implementation_root=root, python_executable=sys.executable,
                                           timeout_seconds=0.5)
    with pytest.raises(PostGWASExecutionError, match="timed out after 0.5 s"):
        adapter.run(request)


def test_evidence_timeout_is_a_typed_execution_error(tmp_path):
    root = make_fake_litagent(tmp_path)
    (root / "src" / "litagent" / "cli.py").write_text(SLEEP, encoding="utf-8")
    adapter = AuthoritativeEvidenceAdapter(implementation_root=root, python_executable=sys.executable,
                                           timeout_seconds=0.5)
    with pytest.raises(EvidenceExecutionError, match="timed out"):
        adapter.retrieve(make_evidence_request(tmp_path), output_dir=tmp_path / "out")


def test_git_provenance_timeout_records_unknown(monkeypatch, tmp_path):
    def slow(*_args, **kwargs):
        assert kwargs["timeout"] == GIT_TIMEOUT_SECONDS
        raise subprocess.TimeoutExpired(cmd="git", timeout=kwargs["timeout"])

    monkeypatch.setattr(pins.subprocess, "run", slow)
    status = pins.pin_status("tool", tmp_path, pins={})
    assert status["observed_commit"] is None and status["matches_pin"] is False
