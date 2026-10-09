import gzip
from pathlib import Path

from gwas_build_agent.tools.column_detector import detect_columns


def test_gwas_ssf_columns(tmp_path: Path):
    p = tmp_path / "ssf.tsv"
    p.write_text("variant_id\tchromosome\tbase_pair_location\teffect_allele\tother_allele\tp_value\nrs1\t1\t100\tA\tG\t0.1\n")
    d = detect_columns(p)
    assert d.mapping["variant_id"] == "variant_id"
    assert d.mapping["chromosome"] == "chromosome"
    assert d.mapping["position"] == "base_pair_location"


def test_plink_like_columns(tmp_path: Path):
    p = tmp_path / "x.tsv.gz"
    with gzip.open(p, "wt") as h:
        h.write("SNP\tCHR\tBP\tA1\tA2\tP\nrs1\t1\t100\tA\tG\t0.1\n")
    d = detect_columns(p)
    assert set(["variant_id", "chromosome", "position"]).issubset(d.mapping)


def test_rsid_is_preferred_over_compound_variant_id(tmp_path: Path):
    p = tmp_path / "harmonized.tsv"
    p.write_text(
        "chromosome\tbase_pair_location\tvariant_id\trsid\n"
        "1\t910255\t1_910255_C_T\trs117086422\n"
    )
    d = detect_columns(p)
    assert d.mapping["variant_id"] == "rsid"
