from __future__ import annotations

from pathlib import Path

import yaml

from gwas_pipeline.readiness_profiles import PROFILE_REQUIREMENTS, dotted_get


def test_canonical_profile_does_not_require_grch38():
    keys = PROFILE_REQUIREMENTS["canonical-grch37-derived-grch38"]
    assert all(not k.startswith("grch38.") for k in keys)
    assert "grch37.af.path" not in keys
    assert "chains.grch38_to_grch37.path" not in keys


def test_dotted_get():
    assert dotted_get({"a": {"b": 3}}, "a.b") == 3
    assert dotted_get({"a": {}}, "a.c") is None
