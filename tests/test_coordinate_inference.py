from gwas_build_agent.agent import GenomeBuildAgent


def test_infer_grch37(reference_pair, sumstats_factory):
    db37, db38 = reference_pair
    s = sumstats_factory("37", n=150)
    r = GenomeBuildAgent().detect(s, infer_coordinates=True, grch37_reference=db37, grch38_reference=db38, min_evaluable=100)
    assert r.status == "BUILD_INFERRED"
    assert r.genome_build == "GRCh37"
    assert r.confidence == "HIGH"
    assert r.diagnostics["grch37_match_rate"] == 1.0


def test_infer_grch38(reference_pair, sumstats_factory):
    db37, db38 = reference_pair
    s = sumstats_factory("38", n=150)
    r = GenomeBuildAgent().detect(s, infer_coordinates=True, grch37_reference=db37, grch38_reference=db38, min_evaluable=100)
    assert r.genome_build == "GRCh38"
    assert r.confidence == "HIGH"


def test_gzip_input(reference_pair, sumstats_factory):
    db37, db38 = reference_pair
    s = sumstats_factory("37", n=150, gzip_output=True)
    r = GenomeBuildAgent().detect(s, infer_coordinates=True, grch37_reference=db37, grch38_reference=db38, min_evaluable=100)
    assert r.genome_build == "GRCh37"


def test_insufficient_evaluable(reference_pair, sumstats_factory):
    db37, db38 = reference_pair
    s = sumstats_factory("37", n=10)
    r = GenomeBuildAgent().detect(s, infer_coordinates=True, grch37_reference=db37, grch38_reference=db38, min_evaluable=100)
    assert r.status == "UNKNOWN"


def test_coordinate_only_is_capped(reference_pair, sumstats_factory):
    db37, db38 = reference_pair
    s = sumstats_factory("38", n=150, with_rsid=False)
    r = GenomeBuildAgent().detect(s, infer_coordinates=True, grch37_reference=db37, grch38_reference=db38, min_evaluable=100)
    assert r.genome_build == "GRCh38"
    assert r.confidence == "MEDIUM"
    assert any("coordinate-only" in w.lower() for w in r.warnings)


def test_filename_can_be_cross_checked(reference_pair, sumstats_factory):
    db37, db38 = reference_pair
    s = sumstats_factory("38", n=150, filename="misleading-Build37.tsv")
    r = GenomeBuildAgent().detect(s, infer_coordinates=True, grch37_reference=db37, grch38_reference=db38, min_evaluable=100)
    assert r.genome_build == "GRCh38"
    assert any("filename" in w.lower() for w in r.warnings)


def test_strong_explicit_conflict_on_validation(reference_pair, sumstats_factory, tmp_path):
    db37, db38 = reference_pair
    s = sumstats_factory("38", n=150, filename="study.tsv")
    m = tmp_path / "study.tsv-meta.yaml"
    m.write_text("genome_assembly: GRCh37\n")
    r = GenomeBuildAgent().detect(
        s, metadata_path=m, validate_coordinates=True,
        grch37_reference=db37, grch38_reference=db38, min_evaluable=100,
    )
    assert r.status == "AMBIGUOUS"
