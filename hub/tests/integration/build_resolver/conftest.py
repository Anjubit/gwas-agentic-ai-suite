from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def resolver_root() -> Path:
    root_value = os.environ.get("GWAS_BUILD_AGENT_ROOT")
    source_value = os.environ.get("GWAS_BUILD_AGENT_SOURCE")
    if source_value and source_value not in sys.path:
        sys.path.insert(0, source_value)
    if importlib.util.find_spec("gwas_build_agent") is None:
        pytest.skip("authoritative gwas-build-agent package is not configured")
    if not root_value:
        pytest.skip("GWAS_BUILD_AGENT_ROOT is required for Git provenance integration tests")
    return Path(root_value)


@pytest.fixture(scope="session")
def build_truth_root() -> Path:
    return Path(__file__).resolve().parents[3] / "benchmarks" / "truth_sets" / "build_resolution"
