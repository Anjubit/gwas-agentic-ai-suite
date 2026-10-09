"""GTF -> gene-interval table: deterministic, fail-closed, counts reconcile; registry entry resolves and verifies."""

from __future__ import annotations

import gzip
import hashlib
import os
from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.supervisor.artifacts import file_uri_path
from gwas_agentic_ai.tools.postgwas.errors import PostGWASInputError
from gwas_agentic_ai.tools.postgwas.gene_reference import COLUMNS, gene_intervals, write_gene_reference
from gwas_agentic_ai.tools.postgwas.references import ROOT_ENV, load_gene_reference

KEY = "gene_intervals_grch37_ensembl87"


def gtf_line(chrom, start, end, gene_id, name="G", biotype="protein_coding", feature="gene", strand="+"):
    attrs = f'gene_id "{gene_id}"; gene_version "1"; gene_name "{name}"; gene_biotype "{biotype}";'
    return "\t".join([chrom, "ensembl", feature, str(start), str(end), ".", strand, ".", attrs]) + "\n"


LINES = [
    "#!genome-build GRCh37.p13\n",
    gtf_line("2", 500, 900, "ENSG3", "GENE3", "lincRNA"),
    gtf_line("1", 300, 400, "ENSG2", "GENE2"),
    gtf_line("1", 300, 400, "ENSG2", "GENE2", feature="transcript"),
    gtf_line("1", 100, 200, "ENSG1", "GENE1", strand="-"),
    gtf_line("GL000192.1", 10, 20, "ENSG9", "SCAFFOLDGENE"),
    gtf_line("X", 50, 60, "ENSG4", "GENE4", "pseudogene"),
]


def test_genes_are_sorted_with_coordinates_copied_and_scaffolds_counted():
    records, report = gene_intervals(LINES)
    assert [(r["gene_id"], r["chromosome"], r["start"], r["end"]) for r in records] == [
        ("ENSG1", "1", 100, 200), ("ENSG2", "1", 300, 400), ("ENSG3", "2", 500, 900), ("ENSG4", "X", 50, 60)]
    assert records[2]["biotype"] == "lincRNA" and records[0]["gene_symbol"] == "GENE1"
    assert report["gene_records"] == 5 and report["written"] == 4
    assert report["excluded_by_reason"] == {"non_primary_contig": 1}


@pytest.mark.parametrize("bad,message", [
    (gtf_line("1", 0, 10, "ENSGX"), "invalid interval"),
    (gtf_line("1", 20, 10, "ENSGX"), "invalid interval"),
    (gtf_line("1", "1.5", 10, "ENSGX"), "non-integer"),
    (gtf_line("1", 1, 10, "ENSGX", strand="."), "strand"),
    ("1\tensembl\tgene\t1\t10\n", "9 tab-separated"),
    ("\t".join(["1", "e", "gene", "1", "10", ".", "+", ".", 'gene_name "A";']) + "\n", "without gene_id"),
    ("\t".join(["1", "e", "gene", "1", "10", ".", "+", ".", "gene_id ENSG1;"]) + "\n", "malformed attribute"),
])
def test_malformed_gene_records_fail_closed(bad, message):
    with pytest.raises(PostGWASInputError, match=message):
        gene_intervals([bad])


def test_duplicate_gene_ids_fail_closed():
    with pytest.raises(PostGWASInputError, match="duplicate"):
        gene_intervals([gtf_line("1", 1, 10, "ENSG1"), gtf_line("2", 1, 10, "ENSG1")])


def test_written_table_is_deterministic_and_hashed(tmp_path):
    gtf = tmp_path / "mini.gtf.gz"
    with gzip.open(gtf, "wt", encoding="utf-8") as handle:
        handle.writelines(LINES)
    first, second = tmp_path / "a.tsv", tmp_path / "b.tsv"
    report = write_gene_reference(gtf, first)
    write_gene_reference(gtf, second)
    assert first.read_bytes() == second.read_bytes()
    assert report["output_sha256"] == hashlib.sha256(first.read_bytes()).hexdigest()
    lines = first.read_text(encoding="utf-8").splitlines()
    assert lines[0].split("\t") == list(COLUMNS)
    assert lines[1] == "ENSG1\tGENE1\tprotein_coding\t1\t100\t200"  # reloaded from the written artifact
    assert len(lines) == 1 + report["written"]


def test_registry_entry_is_relative_and_records_its_source():
    entry = yaml.safe_load((Path(__file__).resolve().parents[3] / "configs" / "postgwas_references.yaml")
                           .read_text(encoding="utf-8"))["references"][KEY]
    assert not entry["path"].startswith("/") and not entry["source"]["path"].startswith("/")
    assert entry["genome_build"] == "GRCh37" and entry["metadata"]["biotype_filter"] == "none"
    assert entry["metadata"]["written"] + entry["metadata"]["excluded_non_primary_contig"] == entry["metadata"]["gene_records"]


def test_loader_fails_closed_on_a_changed_table(tmp_path):
    (tmp_path / "g").mkdir()
    table, source = tmp_path / "g" / "t.tsv", tmp_path / "g" / "s.gtf.gz"
    table.write_text("x\n"), source.write_bytes(b"y")
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    registry = tmp_path / "r.yaml"
    registry.write_text(yaml.safe_dump({"schema_version": "postgwas_reference_registry.v1", "registry_id": "fx",
                                        "references": {"g": {"kind": "gene_reference", "name": "g", "version": "1",
                                                             "genome_build": "GRCh37", "path": "g/t.tsv", "sha256": sha(table),
                                                             "source": {"path": "g/s.gtf.gz", "sha256": sha(source)}}}}))
    path, identity = load_gene_reference("g", registry_path=registry, root=tmp_path)
    assert path == table.resolve() and [a.role for a in identity.artifacts] == ["gene_reference", "gene_reference_source_gtf"]
    table.write_text("changed\n")
    with pytest.raises(PostGWASInputError, match="checksum"):
        load_gene_reference("g", registry_path=registry, root=tmp_path)


@pytest.mark.scientific_external
def test_real_registered_gene_reference_verifies_and_rebuilds_identically(tmp_path):
    if not os.environ.get(ROOT_ENV):
        pytest.skip(f"{ROOT_ENV} is not set; the registered gene reference lives outside the repository")
    path, identity = load_gene_reference(KEY)
    source = file_uri_path(next(a for a in identity.artifacts if a.role == "gene_reference_source_gtf").uri)
    report = write_gene_reference(source, tmp_path / "rebuilt.tsv")
    assert report["output_sha256"] == identity.artifacts[0].sha256  # the converter reproduces the registered table
    assert report["written"] == identity.metadata["written"] == 57773
    assert report["excluded_by_reason"] == {"non_primary_contig": 132}
