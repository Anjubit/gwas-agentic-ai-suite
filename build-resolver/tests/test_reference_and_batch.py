import json
from pathlib import Path

from gwas_build_agent.batch import scan_folder
from gwas_build_agent.reference import SQLiteReference, build_sqlite_reference
from gwas_build_agent.report import write_html, write_json, write_tsv


def test_reference_build_and_lookup(tmp_path: Path):
    src = tmp_path / "ref.tsv"
    src.write_text("rsid\tchr\tbp\nrs1\t1\t123\nrs2\tX\t456\n")
    db = tmp_path / "ref.sqlite"
    stats = build_sqlite_reference(src, db)
    assert stats["inserted"] == 2
    with SQLiteReference(db) as ref:
        assert ref.get_many_ids(["rs1"])["rs1"] == ("1", 123)
        assert ref.contains_coordinate("X", 456)


def test_batch_and_reports(tmp_path: Path):
    (tmp_path / "a-Build37.tsv").write_text("SNP\tCHR\tBP\nrs1\t1\t1\n")
    (tmp_path / "b.tsv").write_text("SNP\tCHR\tBP\nrs1\t1\t1\n")
    rows = scan_folder(tmp_path)
    assert len(rows) == 2
    out = tmp_path / "out"
    out.mkdir()
    write_json(rows, out / "r.json")
    write_tsv(rows, out / "r.tsv")
    write_html(rows, out / "r.html")
    assert json.loads((out / "r.json").read_text())[0]["genome_build"] in {"GRCh37", "UNKNOWN"}
    assert "<html" in (out / "r.html").read_text().lower()
