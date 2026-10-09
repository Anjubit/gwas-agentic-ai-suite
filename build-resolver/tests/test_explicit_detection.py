from pathlib import Path

from gwas_build_agent.agent import GenomeBuildAgent
from gwas_build_agent.tools.build_normalizer import normalize_build


def test_aliases():
    assert normalize_build("hg19") == "GRCh37"
    assert normalize_build("Build37") == "GRCh37"
    assert normalize_build("hg38") == "GRCh38"
    assert normalize_build("GRCh38") == "GRCh38"
    assert normalize_build("Build36") == "OTHER"


def test_metadata_label_without_validation_is_low_confidence(tmp_path: Path):
    # Audit C2: a metadata label alone is unvalidated and must not reach HIGH.
    s = tmp_path / "study.tsv"
    s.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n")
    m = tmp_path / "study.tsv-meta.yaml"
    m.write_text("genome_assembly: GRCh38\n")
    r = GenomeBuildAgent().detect(s, metadata_path=m)
    assert r.genome_build == "GRCh38"
    assert r.confidence == "LOW"
    assert r.requires_review is True
    assert r.method == "metadata"


def test_header_detection(tmp_path: Path):
    s = tmp_path / "study.tsv"
    s.write_text("## genome_build=hg19\nSNP\tCHR\tBP\nrs1\t1\t1\n")
    r = GenomeBuildAgent().detect(s)
    assert r.genome_build == "GRCh37"
    assert r.method == "header"


def test_filename_detection(tmp_path: Path):
    s = tmp_path / "cohort-Build37.tsv"
    s.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n")
    r = GenomeBuildAgent().detect(s)
    assert r.genome_build == "GRCh37"
    assert r.confidence == "LOW"


def test_unsupported_build(tmp_path: Path):
    s = tmp_path / "cohort-Build36.tsv"
    s.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n")
    r = GenomeBuildAgent().detect(s)
    assert r.genome_build == "OTHER"


def test_unknown_is_safe(tmp_path: Path):
    s = tmp_path / "summary_statistics.tsv"
    s.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n")
    r = GenomeBuildAgent().detect(s)
    assert r.status == "UNKNOWN"
    assert r.genome_build == "UNKNOWN"


def test_conflicting_strong_evidence(tmp_path: Path):
    s = tmp_path / "study.tsv"
    s.write_text("## genome_build=GRCh37\nSNP\tCHR\tBP\nrs1\t1\t1\n")
    m = tmp_path / "study.tsv-meta.yaml"
    m.write_text("genome_assembly: GRCh38\n")
    r = GenomeBuildAgent().detect(s, metadata_path=m)
    assert r.status == "AMBIGUOUS"


def test_metadata_overrides_filename(tmp_path: Path):
    s = tmp_path / "study-Build37.tsv"
    s.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n")
    m = tmp_path / "study-Build37.tsv-meta.yaml"
    m.write_text("genome_assembly: GRCh38\n")
    r = GenomeBuildAgent().detect(s, metadata_path=m)
    assert r.genome_build == "GRCh38"
    assert any("Filename evidence conflicts" in w for w in r.warnings)


def test_malformed_yaml_safe(tmp_path: Path):
    s = tmp_path / "study.tsv"
    s.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n")
    m = tmp_path / "study.tsv-meta.yaml"
    m.write_text("genome_assembly: [not closed\n")
    r = GenomeBuildAgent().detect(s, metadata_path=m)
    assert r.genome_build == "UNKNOWN"
    assert any("Could not parse" in w for w in r.warnings)
