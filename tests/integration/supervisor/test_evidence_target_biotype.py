"""Literature target selection prefers the policy's biotype (protein_coding) and records every fallback."""

from __future__ import annotations

from pathlib import Path

import pytest

from gwas_agentic_ai.contracts.base import ReferenceIdentityV1
from gwas_agentic_ai.supervisor import load_policy
from gwas_agentic_ai.supervisor.artifacts import artifact_ref
from gwas_agentic_ai.supervisor.errors import SupervisorIntegrityError
from gwas_agentic_ai.supervisor.executor import apply_biotype_preference, gene_reference_biotypes
from supervisor_helpers import POLICY_PATH, FakePostGWAS, ActionScript, happy_script, start, tools

POLICY = load_policy(POLICY_PATH).evidence_targets
ORDERED = [{"gene": f"G{i}", "gene_id": f"E{i}", "tool_rank": i, "evidence_tier": "t"} for i in range(1, 6)]


class _Result:
    def __init__(self, references):
        self.annotation_references = references


def _gene_reference(path: Path, text: str) -> ReferenceIdentityV1:
    path.write_text(text, encoding="utf-8")
    return ReferenceIdentityV1(reference_id="genes", name="genes", version="1", genome_build="GRCh37",
                               artifacts=[artifact_ref(path, artifact_id="genes:table", role="gene_reference")])


def test_production_policy_prefers_protein_coding():
    assert POLICY.preferred_biotype == "protein_coding"
    assert POLICY.policy_version == "1.2.0"


def test_only_preferred_biotype_genes_are_selected_in_rank_order():
    biotypes = {"E1": "lincRNA", "E2": "protein_coding", "E3": "pseudogene", "E4": "protein_coding", "E5": "lincRNA"}
    selected, record, _ = apply_biotype_preference(ORDERED, POLICY, biotypes)
    assert [item["gene"] for item in selected] == ["G2", "G4"]
    assert record["basis"] == "PREFERRED_BIOTYPE"


def test_no_preferred_biotype_falls_back_to_rank_order_and_says_why():
    selected, record, warnings = apply_biotype_preference(ORDERED, POLICY, {f"E{i}": "lincRNA" for i in range(1, 6)})
    assert [item["gene"] for item in selected] == ["G1", "G2", "G3"]
    assert record["basis"] == "FALLBACK_NO_PREFERRED_BIOTYPE"
    assert "no ranked gene has biotype protein_coding" in record["reason"] and record["reason"] in warnings


def test_missing_biotype_source_falls_back_and_records_the_reason():
    selected, record, warnings = apply_biotype_preference(ORDERED, POLICY, None, "post-GWAS result records no gene reference")
    assert [item["gene"] for item in selected] == ["G1", "G2", "G3"]
    assert record == {"preferred_biotype": "protein_coding", "basis": "FALLBACK_BIOTYPE_UNAVAILABLE",
                      "reason": "post-GWAS result records no gene reference"}
    assert warnings


def test_gene_absent_from_reference_is_never_preferred():
    selected, _, warnings = apply_biotype_preference(ORDERED, POLICY, {"E2": "protein_coding"})
    assert [item["gene"] for item in selected] == ["G2"]
    assert any("G1 is not in the gene reference" in item for item in warnings)


def test_gene_reference_biotypes_are_read_by_gene_id(tmp_path):
    reference = _gene_reference(tmp_path / "g.tsv", "gene_id\tgene_symbol\tbiotype\nE1\tG1\tprotein_coding\n")
    assert gene_reference_biotypes(_Result([reference])) == ({"E1": "protein_coding"}, None)


def test_gene_reference_without_biotype_column_is_unavailable(tmp_path):
    reference = _gene_reference(tmp_path / "g.tsv", "gene_id\tgene_symbol\nE1\tG1\n")
    biotypes, reason = gene_reference_biotypes(_Result([reference]))
    assert biotypes is None and "no gene_id/biotype columns" in reason


def test_changed_gene_reference_fails_closed(tmp_path):
    reference = _gene_reference(tmp_path / "g.tsv", "gene_id\tgene_symbol\tbiotype\nE1\tG1\tprotein_coding\n")
    (tmp_path / "g.tsv").write_text("gene_id\tgene_symbol\tbiotype\nE1\tG1\tlincRNA\n", encoding="utf-8")
    with pytest.raises(SupervisorIntegrityError):
        gene_reference_biotypes(_Result([reference]))


def _search_observation(tmp_path, postgwas):
    supervisor = start(tmp_path, ActionScript(happy_script()), tool_set=tools(tmp_path, postgwas=postgwas))
    supervisor.run()
    return next(o for o in supervisor.state.observations if o.action_id.endswith("005")).structured_result


def test_supervisor_records_protein_coding_selection(tmp_path):
    genes = [("E1", "LNC1", "1"), ("E2", "PC1", "2"), ("E3", "PSEUDO1", "3")]
    biotypes = {"E1": "lincRNA", "E2": "protein_coding", "E3": "pseudogene"}
    result = _search_observation(tmp_path, FakePostGWAS(genes, biotypes=biotypes))
    assert [t["gene"] for t in result["selected_targets"]] == ["PC1"]
    assert result["selected_targets"][0]["biotype"] == "protein_coding"
    assert result["biotype_preference"]["basis"] == "PREFERRED_BIOTYPE"


def test_supervisor_records_fallback_when_no_protein_coding_gene(tmp_path):
    genes = [("E1", "LNC1", "1"), ("E2", "LNC2", "2")]
    result = _search_observation(tmp_path, FakePostGWAS(genes, biotypes={"E1": "lincRNA", "E2": "lincRNA"}))
    assert [t["gene"] for t in result["selected_targets"]] == ["LNC1", "LNC2"]
    assert result["biotype_preference"]["basis"] == "FALLBACK_NO_PREFERRED_BIOTYPE"


def test_report_records_the_biotype_selection_basis(tmp_path):
    from supervisor_helpers import now
    from gwas_agentic_ai.supervisor.report import build_report, render_markdown

    genes = [("E1", "LNC1", "1"), ("E2", "PC1", "2")]
    supervisor = start(tmp_path, ActionScript(happy_script()),
                       tool_set=tools(tmp_path, postgwas=FakePostGWAS(genes, biotypes={"E1": "lincRNA", "E2": "protein_coding"})))
    supervisor.run()
    report = build_report(supervisor.state, kind="FINAL", generated_at=now(), run_dir=supervisor._run.path)
    assert report.literature_retrieval["biotype_preference"]["basis"] == "PREFERRED_BIOTYPE"
    assert "Biotype preference: protein_coding; PREFERRED_BIOTYPE" in render_markdown(report)
