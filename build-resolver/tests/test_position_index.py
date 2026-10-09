"""Compact position index for paired build references (audit M4 runtime).

The index must answer exactly what streaming the source table answers: same id -> coordinate
sets, same coordinate hits, same scanned/valid/malformed row counts.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import pytest

from gwas_build_agent.agent import GenomeBuildAgent
from gwas_build_agent.cli import main as cli_main
from gwas_build_agent.exceptions import ReferenceError
from gwas_build_agent.reference import build_position_index, detect_reference_format, open_reference
from gwas_build_agent.reference.table_reference import TabularReferenceProvider

TABLE = (
    "SNPID\trsID\tCHR\tPOS\tNEA\tEA\n"
    "1:100:A:G\trs1\t1\t100\tA\tG\n"
    "1:200:A:G\trs2\t1\t200\tA\tG\n"
    "5:200:A:G\trs2\t5\t200\tA\tG\n"          # one rsID at two coordinates
    "1:300:A:G\t\t1\t300\tA\tG\n"             # empty rsID -> skipped (no variant ID), not indexed
    "X:400:A:G\trs4\tX\t400\tA\tG\n"
    "23:500:A:G\trs5\t23\t500\tA\tG\n"         # 23 -> X
    "MT:600:A:G\trs6\tchrM\t600\tA\tG\n"       # chrM -> MT
    "1:700:A:G\trs7\t1\tnotapos\tA\tG\n"       # malformed position
    "2:800:A:G\tesv123\t2\t800\tA\tG\n"        # non-rs identifier
    "22:900:A:G\tRS9\t22\t900\tA\tG\n"         # upper-case rs
)
IDS = {"rs1", "rs2", "rs4", "rs5", "rs6", "rs7", "rs9", "esv123", "rs404", "", "1:300:a:g"}
COORDS = {("1", 100), ("1", 300), ("5", 200), ("X", 500), ("MT", 600), ("2", 800), ("7", 1)}


@pytest.fixture
def table(tmp_path: Path) -> Path:
    path = tmp_path / "ref.txt.gz"
    with gzip.open(path, "wt") as handle:
        handle.write(TABLE)
    return path


@pytest.fixture
def index(table: Path, tmp_path: Path) -> Path:
    out = tmp_path / "ref.gbaidx"
    build_position_index(table, out)
    return out


def _as_comparable(result):
    return (
        {k: sorted(v) for k, v in result.id_coordinates.items()},
        sorted(result.coordinates_found),
        (result.rows_scanned, result.valid_rows, result.malformed_rows, result.skipped_no_variant_id_rows),
    )


def test_index_lookups_equal_streamed_table_lookups(table, index):
    with TabularReferenceProvider(table) as streamed, open_reference(index) as indexed:
        assert indexed.provider_type == "position_index"
        assert _as_comparable(indexed.lookup(IDS, COORDS)) == _as_comparable(streamed.lookup(IDS, COORDS))


def test_index_header_records_source_checksum_and_counts(table, index):
    with open_reference(index) as indexed:
        header = indexed.header
    assert header["source"]["sha256"] == hashlib.sha256(table.read_bytes()).hexdigest()
    assert header["counts"] == {"rows_scanned": 10, "valid_rows": 8, "malformed_rows": 1,
                                "skipped_no_variant_id_rows": 1}
    assert header["other_ids"] == {"esv123": [["2", 800]]}


def test_format_is_detected_by_signature(index):
    assert detect_reference_format(index) == "position_index"


def test_truncated_index_fails_closed(index):
    data = index.read_bytes()
    index.write_bytes(data[: len(data) - 8])
    with pytest.raises(ReferenceError):
        with open_reference(index) as indexed:
            indexed.lookup({"rs1"}, set())


def test_inference_with_index_equals_inference_with_tables(tmp_path):
    rows37, rows38 = ["variant_id\tchromosome\tposition"], ["variant_id\tchromosome\tposition"]
    summary = ["SNP\tCHR\tBP\tA1\tA2"]
    for i in range(1, 301):
        chrom = str(((i - 1) % 22) + 1)
        rows37.append(f"rs{i}\t{chrom}\t{100000 + i}")
        rows38.append(f"rs{i}\t{chrom}\t{200000 + i}")
        summary.append(f"rs{i}\t{chrom}\t{100000 + i}\tA\tG")
    t37, t38, s = tmp_path / "r37.tsv", tmp_path / "r38.tsv", tmp_path / "s.tsv"
    t37.write_text("\n".join(rows37) + "\n")
    t38.write_text("\n".join(rows38) + "\n")
    s.write_text("\n".join(summary) + "\n")
    i37, i38 = tmp_path / "r37.gbaidx", tmp_path / "r38.gbaidx"
    build_position_index(t37, i37)
    build_position_index(t38, i38)
    agent = GenomeBuildAgent()
    kwargs = dict(infer_coordinates=True, min_evaluable=100, sample_size=200)
    by_table = agent.detect(s, grch37_reference=t37, grch38_reference=t38, **kwargs)
    by_index = agent.detect(s, grch37_reference=i37, grch38_reference=i38, **kwargs)
    assert (by_index.genome_build, by_index.confidence) == (by_table.genome_build, by_table.confidence)
    for key in ("grch37_matches", "grch38_matches", "variants_evaluable", "grch37_match_rate", "grch38_match_rate", "sampling"):
        assert by_index.diagnostics[key] == by_table.diagnostics[key]
    assert by_index.diagnostics["references"]["GRCh37"]["provider_type"] == "position_index"


def test_cli_builds_index(table, tmp_path, capsys):
    out = tmp_path / "cli.gbaidx"
    assert cli_main(["build-position-index", str(table), str(out)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["index"] == str(out)
    assert report["sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    assert report["counts"]["valid_rows"] == 8
