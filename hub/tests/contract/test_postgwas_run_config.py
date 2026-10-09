"""postgwas_run_config.v1: explicit positional_only declaration with fixed thresholds; everything else fails closed."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.tools.postgwas.errors import PostGWASInputError
from gwas_agentic_ai.tools.postgwas.run_config import load_postgwas_run_config

REPO = Path(__file__).resolve().parents[2]
COMMITTED = REPO / "configs" / "postgwas" / "positional_only_grch37.yaml"


def gene_registry(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "refs"
    (root / "genes").mkdir(parents=True)
    specs = {}
    for name, text in (("genes.tsv", "gene_id\tgene_symbol\tbiotype\tchromosome\tstart\tend\n"),
                       ("genes.gtf.gz", "fixture gtf\n")):
        path = root / "genes" / name
        path.write_text(text, encoding="utf-8")
        specs[name] = {"path": f"genes/{name}", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    registry = tmp_path / "registry.yaml"
    registry.write_text(yaml.safe_dump({
        "schema_version": "postgwas_reference_registry.v1", "registry_id": "fixture",
        "references": {"gene_intervals_grch37_ensembl87": {
            "kind": "gene_reference", "name": "fixture genes", "version": "1", "genome_build": "GRCh37",
            **specs["genes.tsv"], "source": specs["genes.gtf.gz"]}},
    }), encoding="utf-8")
    return registry, root


def write_config(tmp_path: Path, mutate=None) -> Path:
    payload = yaml.safe_load(COMMITTED.read_text(encoding="utf-8"))
    if mutate:
        mutate(payload)
    path = tmp_path / "postgwas.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return path


def load(tmp_path: Path, mutate=None):
    registry, root = gene_registry(tmp_path)
    return load_postgwas_run_config(write_config(tmp_path, mutate), registry_path=registry, root=root)


def test_committed_config_declares_positional_only_with_fixed_thresholds(tmp_path):
    configuration, references = load(tmp_path)
    assert configuration["clumping"] == {"p1": 5e-8, "p2": 1e-2, "r2": 0.1, "kb": 250}
    assert configuration["annotation"]["mode"] == "positional_only"
    assert configuration["annotation"]["proximity_window"] == 250000
    assert configuration["annotation"]["vep_not_run_reason"] == "GRCh37 VEP cache exceeds local disk"
    assert [item.reference_id for item in references] == ["fixture:gene_intervals_grch37_ensembl87"]


def test_other_annotation_mode_fails_closed(tmp_path):
    with pytest.raises(PostGWASInputError, match="unsupported annotation mode"):
        load(tmp_path, lambda p: p["annotation"].update(mode="vep"))


def test_missing_mode_fails_closed(tmp_path):
    with pytest.raises(PostGWASInputError, match="exactly the keys"):
        load(tmp_path, lambda p: p["annotation"].pop("mode"))


def test_unknown_key_fails_closed(tmp_path):
    with pytest.raises(PostGWASInputError, match="exactly the keys"):
        load(tmp_path, lambda p: p["clumping"].update(p3=1e-3))


def test_vep_status_other_than_not_run_fails_closed(tmp_path):
    with pytest.raises(PostGWASInputError, match="NOT_RUN"):
        load(tmp_path, lambda p: p["annotation"]["vep"].update(status="RUN"))


def test_empty_vep_reason_fails_closed(tmp_path):
    with pytest.raises(PostGWASInputError, match="NOT_RUN"):
        load(tmp_path, lambda p: p["annotation"]["vep"].update(reason=""))


def test_non_numeric_threshold_fails_closed(tmp_path):
    with pytest.raises(PostGWASInputError, match="clumping.kb"):
        load(tmp_path, lambda p: p["clumping"].update(kb="250"))


def test_unregistered_gene_reference_fails_closed(tmp_path):
    with pytest.raises(PostGWASInputError, match="no gene reference"):
        load(tmp_path, lambda p: p["annotation"].update(gene_reference_key="missing"))


def test_committed_config_resolves_the_real_registered_gene_table():
    if not os.environ.get("GWAS_POSTGWAS_REFERENCE_ROOT"):
        pytest.skip("GWAS_POSTGWAS_REFERENCE_ROOT is not set; the registered gene reference lives outside the repository")
    configuration, references = load_postgwas_run_config(COMMITTED)
    assert Path(configuration["annotation"]["gene_reference"]).is_file()
    assert references[0].reference_id == "postgwas-grch37-2026-10-06:gene_intervals_grch37_ensembl87"
