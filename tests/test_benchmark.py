from pathlib import Path

from gwas_build_agent.benchmark import benchmark_catalog_folder


def test_catalog_declared_benchmark(tmp_path: Path):
    s = tmp_path / "study.tsv"
    s.write_text("SNP\tCHR\tBP\nrs1\t1\t100\n")
    m = tmp_path / "study.tsv-meta.yaml"
    m.write_text("genome_assembly: GRCh38\n")
    rows, summary = benchmark_catalog_folder(tmp_path)
    assert summary["evaluable"] == 1
    assert summary["passed"] == 1
    assert rows[0]["expected_build"] == "GRCh38"
