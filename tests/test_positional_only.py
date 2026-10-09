from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
import yaml

from gwas_postgwas.annotation.gene_mapping import GeneInterval, map_leads_to_genes_positional
from gwas_postgwas.cli import main
from gwas_postgwas.exceptions import AnnotationError, GenomeBuildMismatchError
from gwas_postgwas.loci.locus_definition import LocusRecord
from gwas_postgwas.workflow import annotation_mode
from tests.test_cli import write_fake_plink, write_inputs

REASON = "GRCh37 VEP cache exceeds local disk"


def locus(build="GRCh37"):
    # Lead rs1 at 1:100; clump member rs2 sits at 1:1000.
    return LocusRecord(
        "L0001", "rs1", "1", 100, 1e-9, ("rs1", "rs2"), 2,
        "genome_wide_significant", 5e-8, 1e-2, 0.1, 250,
        "ref", "EUR", build, "plink1.9", ("plink",),
    )


GENES = [
    GeneInterval("ENSG1", "GENE1", "1", 90, 110, "GRCh37"),
    GeneInterval("ENSG2", "GENE2", "1", 130, 180, "GRCh37"),
    GeneInterval("ENSG3", "GENE3", "1", 1000, 1100, "GRCh37"),
    GeneInterval("ENSG4", "GENE4", "2", 90, 110, "GRCh37"),
]


def positional_config(genes: Path, **overrides):
    annotation = {
        "mode": "positional_only",
        "genome_build": "GRCh37",
        "gene_reference": str(genes),
        "gene_reference_build": "GRCh37",
        "proximity_window": 250000,
        "vep_not_run_reason": REASON,
    }
    annotation.update(overrides)
    return annotation


def test_positional_mapping_uses_lead_position_only():
    evidence = map_leads_to_genes_positional(
        [locus()], gwas_build="GRCh37", gene_intervals=GENES, gene_reference_build="GRCh37",
        proximity_window=500,
    )
    assert {row.variant_id for row in evidence} == {"rs1"}
    assert "ENSG3" not in {row.gene_id for row in evidence}  # overlaps member rs2, 900 bp from the lead


def test_positional_mapping_applies_nearest_proximity_overlap_rules():
    evidence = map_leads_to_genes_positional(
        [locus()], gwas_build="GRCh37", gene_intervals=GENES, gene_reference_build="GRCh37",
        proximity_window=500,
    )
    methods = {(row.gene_id, row.mapping_method, row.distance_bp) for row in evidence}
    assert methods == {("ENSG1", "nearest", 0), ("ENSG1", "overlap", 0), ("ENSG2", "proximity", 30)}
    assert {row.source for row in evidence} == {"gene_reference"}


def test_positional_mapping_requires_gene_intervals():
    with pytest.raises(AnnotationError):
        map_leads_to_genes_positional(
            [locus()], gwas_build="GRCh37", gene_intervals=[], gene_reference_build="GRCh37"
        )


def test_positional_mapping_rejects_gene_reference_build_mismatch():
    with pytest.raises(GenomeBuildMismatchError):
        map_leads_to_genes_positional(
            [locus()], gwas_build="GRCh37", gene_intervals=GENES, gene_reference_build="GRCh38"
        )


def test_undeclared_mode_is_vep_not_positional():
    assert annotation_mode({"genome_build": "GRCh37"}) == "vep"


def test_unknown_annotation_mode_fails_closed():
    with pytest.raises(AnnotationError, match="Unsupported annotation mode"):
        annotation_mode({"mode": "POSITIONAL", "genome_build": "GRCh37"})


def test_positional_only_rejects_vep_configuration(tmp_path):
    with pytest.raises(AnnotationError, match="must not configure VEP"):
        annotation_mode(positional_config(tmp_path / "genes.tsv", precomputed_json="vep.json"))


def test_positional_only_requires_vep_not_run_reason(tmp_path):
    with pytest.raises(AnnotationError, match="vep_not_run_reason"):
        annotation_mode(positional_config(tmp_path / "genes.tsv", vep_not_run_reason=""))


def test_positional_only_run_writes_lead_evidence_and_vep_not_run(tmp_path, capsys):
    summary, reference, _, genes = write_inputs(tmp_path)
    output = tmp_path / "results"
    config = {
        "genome_build": "GRCh37",
        "plink_executable": str(write_fake_plink(tmp_path)),
        "reference_panel": {
            "path": str(reference), "genome_build": "GRCh37", "ancestry": "EUR",
            "source": "synthetic test panel", "reference_identifier": "fixture-panel",
        },
        "clumping": {"p1": 5e-8, "p2": 1e-2, "r2": 0.1, "kb": 250},
        "annotation": positional_config(genes),
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    assert main(["run", str(summary), "--config", str(config_path), "--output", str(output)]) == 0
    capsys.readouterr()

    with (output / "mapping" / "gene_evidence.tsv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    assert {(row["gene_id"], row["mapping_method"], row["distance_bp"]) for row in rows} == {
        ("ENSG1", "nearest", "0"), ("ENSG1", "overlap", "0"), ("ENSG2", "proximity", "30"),
    }
    assert {row["variant_id"] for row in rows} == {"rs1"}
    manifest = json.loads((output / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["vep"] == {"status": "NOT_RUN", "reason": REASON}
    assert "vep_annotations" not in {item["role"] for item in manifest["inputs"]}
    assert not (output / "annotation").exists()
