"""Config-driven governed runs (scripts/run_pipeline.py)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.orchestration.run_config import harmonisation_reference_identity, load_run_config

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "benchmarks" / "truth_sets" / "harmonisation" / "reference_checksums.yaml"


def test_run_config_resolves_relative_paths_and_env_overrides(tmp_path, monkeypatch):
    config = tmp_path / "run.yaml"
    config.write_text(yaml.safe_dump({
        "schema_version": "run_config.v1", "run_id": "demo", "summary_path": "input.tsv",
        "mapping_path": "mapping.yaml", "study_config_path": "study.yaml",
        "qc_profile_path": "${GWAS_HARMONISER_ROOT}/configs/default_qc_profile.yaml",
        "reference_bundle_path": "${GWAS_HARMONISER_ROOT}/reference_bundles/b.yaml",
        "gate_policy": {"policy_id": "high-only", "proceed_confidences": ["HIGH"]},
    }))
    monkeypatch.setenv("GWAS_HARMONISER_ROOT", "/opt/harmoniser")
    run = load_run_config(config)
    assert run.run_id == "demo"
    assert run.summary_path == tmp_path / "input.tsv"
    assert run.qc_profile_path == Path("/opt/harmoniser/configs/default_qc_profile.yaml")
    assert run.palindrome_eaf_rule is False
    assert [c.value for c in run.gate_policy.proceed_confidences] == ["HIGH"]


def test_unresolved_environment_variable_fails_loudly(tmp_path, monkeypatch):
    monkeypatch.delenv("GWAS_UNSET_FOR_TEST", raising=False)
    config = tmp_path / "run.yaml"
    config.write_text(yaml.safe_dump({"schema_version": "run_config.v1", "run_id": "x",
                                      "summary_path": "${GWAS_UNSET_FOR_TEST}/a.tsv"}))
    with pytest.raises(ValueError, match="GWAS_UNSET_FOR_TEST"):
        load_run_config(config)


def test_reference_identity_includes_af_assets_only_when_the_eaf_rule_is_on(tmp_path):
    base = harmonisation_reference_identity(REGISTRY, tmp_path, include_af=False)
    roles = {artifact.role for artifact in base.artifacts}
    assert roles == {"grch37_fasta", "grch37_fasta_index", "grch37_dbsnp", "grch37_dbsnp_index", "grch37_to_grch38_chain"}
    with_af = harmonisation_reference_identity(REGISTRY, tmp_path, include_af=True)
    assert {"grch37_af", "grch37_af_index"} <= {artifact.role for artifact in with_af.artifacts}


def test_repository_howard_run_config_is_valid(monkeypatch):
    monkeypatch.setenv("GWAS_HARMONISER_ROOT", "/h")
    monkeypatch.setenv("GWAS_BUILD_HOWARD_INPUT", "/data/howard.tab")
    run = load_run_config(ROOT / "configs" / "run_configs" / "howard2019" / "howard2019_10k.yaml")
    assert run.summary_path == Path("/data/howard.tab")
    assert run.mapping_path == ROOT / "configs" / "run_configs" / "howard2019" / "mapping.yaml"
    assert yaml.safe_load(run.mapping_path.read_text())["pvalue_scale"] == "raw"
