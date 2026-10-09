from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def pytest_addoption(parser):
    parser.addoption("--reference-bundle", action="store", default=None,
                     help="external GWAS harmonization reference bundle YAML")


@pytest.fixture
def reference_bundle(request):
    value = request.config.getoption("--reference-bundle") or os.getenv("GWAS_HARMONIZATION_REFERENCE_BUNDLE")
    if not value:
        pytest.skip("reference integration test requires --reference-bundle or GWAS_HARMONIZATION_REFERENCE_BUNDLE")
    path = Path(value).expanduser().resolve()
    if not path.exists():
        pytest.fail(f"reference bundle does not exist: {path}")
    return path
