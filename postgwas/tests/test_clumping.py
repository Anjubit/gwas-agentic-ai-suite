from __future__ import annotations

from pathlib import Path

import pytest

from gwas_postgwas.exceptions import ExternalToolError, GenomeBuildMismatchError, ReferencePanelError
from gwas_postgwas.loci.clumping import (
    ClumpConfig,
    LDReferencePanel,
    Plink19Backend,
    parse_plink_clumped,
    require_matching_builds,
)


def panel(path="ref"):
    return LDReferencePanel(
        path=path,
        genome_build="GRCh37",
        ancestry="EUR",
        source="1000 Genomes",
        reference_identifier="1KG-EUR-GRCh37",
    )


def test_reference_metadata_is_required():
    with pytest.raises(ReferencePanelError):
        LDReferencePanel("ref", "GRCh37", "", "source", "id")


def test_build_mismatch_stops():
    with pytest.raises(GenomeBuildMismatchError):
        require_matching_builds("GRCh38", "GRCh37", "LD reference")


def test_plink_command_records_all_parameters():
    command = Plink19Backend("plink").build_command(
        "input.tsv", panel(), "out/run", ClumpConfig(p1=1e-4, p2=0.01, r2=0.2, kb=250)
    )
    assert command[:3] == ["plink", "--bfile", "ref"]
    assert command[command.index("--clump-p1") + 1] == "0.0001"
    assert command[command.index("--clump-r2") + 1] == "0.2"


def test_parse_plink_clumped(tmp_path):
    path = tmp_path / "x.clumped"
    path.write_text(
        " CHR F SNP BP P TOTAL NSIG S05 S01 S001 S0001 SP2\n"
        " 1 1 rs1 100 1e-9 2 1 0 0 0 1 rs2(1),rs3(1)\n",
        encoding="utf-8",
    )
    rows = parse_plink_clumped(path)
    assert rows[0].lead_variant == "rs1"
    assert rows[0].members == ("rs2", "rs3")


def test_empty_clump_output(tmp_path):
    path = tmp_path / "x.clumped"
    path.write_text("No significant --clump results.\n", encoding="utf-8")
    assert parse_plink_clumped(path) == []


def test_missing_plink_is_structured_error():
    with pytest.raises(ExternalToolError):
        Plink19Backend("definitely-not-a-real-plink").resolve_executable()


def test_missing_reference_panel_files(tmp_path):
    with pytest.raises(ReferencePanelError):
        panel(str(tmp_path / "missing")).require_plink_files()

