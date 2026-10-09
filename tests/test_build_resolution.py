from __future__ import annotations

from pathlib import Path

from gwas_pipeline.build_resolution import resolve_build, resolve_for_current_runner


def test_filename_grch37(tmp_path):
    p = tmp_path / "study_GRCh37.tsv"
    p.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    result = resolve_build(p)
    assert result["status"] == "RESOLVED"
    assert result["genome_build"] == "GRCh37"


def test_grch38_stopped(tmp_path):
    p = tmp_path / "study_hg38.tsv"
    p.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    result = resolve_for_current_runner(p)
    assert result["status"] == "UNSUPPORTED_FOR_RUNNER"
    assert result["runner_supported"] is False
