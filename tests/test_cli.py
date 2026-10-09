from __future__ import annotations

import json
from pathlib import Path

import yaml

from gwas_postgwas.cli import main


def write_fake_plink(tmp_path: Path) -> Path:
    executable = tmp_path / "plink"
    executable.write_text(
        "#!/usr/bin/env python3\n"
        "import pathlib, sys\n"
        "if '--version' in sys.argv:\n"
        "    print('PLINK v1.90b6.26 64-bit')\n"
        "    raise SystemExit(0)\n"
        "out = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])\n"
        "out.with_suffix('.clumped').write_text(\n"
        "    'CHR F SNP BP P TOTAL NSIG S05 S01 S001 S0001 SP2\\n'\n"
        "    '1 1 rs1 100 1e-9 2 1 0 0 0 1 rs2(1)\\n'\n"
        ")\n",
        encoding="utf-8",
    )
    executable.chmod(0o755)
    return executable


def write_inputs(tmp_path: Path):
    summary = tmp_path / "sumstats.tsv"
    summary.write_text(
        "chromosome\tposition\tvariant_id\teffect_allele\tother_allele\t"
        "reference_allele\talternate_allele\tp_value\n"
        "1\t100\trs1\tG\tA\tA\tG\t1e-9\n"
        "1\t150\trs2\tT\tC\tC\tT\t1e-6\n",
        encoding="utf-8",
    )
    reference = tmp_path / "reference"
    for suffix in (".bed", ".bim", ".fam"):
        Path(f"{reference}{suffix}").write_bytes(b"fixture")
    annotations = tmp_path / "vep.json"
    annotations.write_text(
        json.dumps([{
            "id": "rs1", "assembly_name": "GRCh37", "seq_region_name": "1",
            "start": 100, "end": 100, "allele_string": "A/G",
            "most_severe_consequence": "missense_variant",
            "transcript_consequences": [{
                "gene_id": "ENSG1", "gene_symbol": "GENE1",
                "consequence_terms": ["missense_variant"], "impact": "MODERATE"
            }]
        }]),
        encoding="utf-8",
    )
    genes = tmp_path / "genes.tsv"
    genes.write_text(
        "gene_id\tgene_symbol\tchromosome\tstart\tend\n"
        "ENSG1\tGENE1\t1\t90\t110\n"
        "ENSG2\tGENE2\t1\t130\t180\n",
        encoding="utf-8",
    )
    return summary, reference, annotations, genes


def test_inspect_cli_machine_readable(tmp_path, capsys):
    summary, _, _, _ = write_inputs(tmp_path)
    assert main(["inspect", str(summary), "--genome-build", "GRCh37"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "VALID"
    assert payload["valid_rows"] == 2


def test_end_to_end_run_cli_and_manifest(tmp_path, capsys):
    summary, reference, annotations, genes = write_inputs(tmp_path)
    fake_plink = write_fake_plink(tmp_path)
    output = tmp_path / "results"
    config = {
        "genome_build": "GRCh37",
        "plink_executable": str(fake_plink),
        "reference_panel": {
            "path": str(reference),
            "genome_build": "GRCh37",
            "ancestry": "EUR",
            "source": "synthetic test panel",
            "reference_identifier": "fixture-panel",
        },
        "clumping": {"p1": 5e-8, "p2": 1e-5, "r2": 0.1, "kb": 250},
        "annotation": {
            "genome_build": "GRCh37",
            "precomputed_json": str(annotations),
            "version": "fixture",
            "gene_reference": str(genes),
            "gene_reference_build": "GRCh37",
            "proximity_window": 250000,
        },
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    assert main([
        "run", str(summary), "--config", str(config_path), "--output", str(output)
    ]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "COMPLETED"
    assert result["loci"] == 1
    assert result["prioritised_genes"] == 2
    assert (output / "result.json").is_file()
    assert (output / "clumping" / "loci.tsv").is_file()
    assert (output / "mapping" / "gene_evidence.tsv").is_file()
    assert (output / "prioritisation" / "gene_prioritisation.tsv").is_file()
    assert (output / "report.md").is_file()
    manifest = json.loads((output / "run_manifest.json").read_text())
    assert manifest["reference_panel"]["ancestry"] == "EUR"
    assert manifest["thresholds"]["p1"] == 5e-8
    assert manifest["inputs"][0]["sha256"]
    report = (output / "report.md").read_text()
    assert "does not establish that a gene is causal" in report


def test_cli_reports_build_mismatch_without_running_plink(tmp_path, capsys):
    summary, reference, _, _ = write_inputs(tmp_path)
    fake_plink = write_fake_plink(tmp_path)
    code = main([
        "clump", str(summary), "--genome-build", "GRCh38",
        "--reference", str(reference), "--reference-genome-build", "GRCh37",
        "--reference-ancestry", "EUR", "--reference-source", "fixture",
        "--reference-id", "fixture", "--plink", str(fake_plink),
        "--output", str(tmp_path / "out"),
    ])
    assert code == 2
    payload = json.loads(capsys.readouterr().err)
    assert payload["error_code"] == "genome_build_mismatch"
    assert not (tmp_path / "out" / "plink_clump.clumped").exists()


def test_existing_results_are_not_overwritten(tmp_path, capsys):
    summary, reference, _, _ = write_inputs(tmp_path)
    fake_plink = write_fake_plink(tmp_path)
    output = tmp_path / "existing"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("unchanged", encoding="utf-8")
    code = main([
        "clump", str(summary), "--genome-build", "GRCh37",
        "--reference", str(reference), "--reference-genome-build", "GRCh37",
        "--reference-ancestry", "EUR", "--reference-source", "fixture",
        "--reference-id", "fixture", "--plink", str(fake_plink),
        "--output", str(output),
    ])
    assert code == 2
    assert marker.read_text(encoding="utf-8") == "unchanged"
    assert "refusing to overwrite" in capsys.readouterr().err
