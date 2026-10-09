"""SYNTHETIC validation tooling: generator, truth semantics, evaluator, plots, references, reporting."""

from __future__ import annotations

import csv
import itertools
import json
import math

import pytest

from gwas_agentic_ai.contracts.supervisor import EvidenceTargetPolicyV1
from gwas_agentic_ai.reporting import plots
from gwas_agentic_ai.supervisor.executor import select_evidence_targets
from gwas_agentic_ai.synthetic import generator, references
from gwas_agentic_ai.synthetic.evaluation import evaluate
from gwas_agentic_ai.synthetic.generator import COMPLEMENT, Site, SyntheticConfig, generate
from gwas_agentic_ai.synthetic.pipeline import _truth_isolated
from gwas_agentic_ai.tools.evidence.errors import EvidenceInputError

PAIRS = [("A", "G"), ("C", "T"), ("G", "A"), ("T", "C"), ("A", "C"), ("G", "T"), ("A", "T"), ("C", "G")]


def sites() -> list[Site]:
    result = []
    for index, (ref, alt) in zip(range(800), itertools.cycle(PAIRS)):
        result.append(Site("background", str(1 + index % 22), 1_000_000 + index * 1000, f"rs{100000 + index}", ref, alt,
                           1, 2_000_000 + index * 1000))
    for w in range(5):
        for i in range(9):
            result.append(Site(f"signal_{w + 1}", "3", 50_000_000 + w * 1_000_000 + i * 500, f"rs{900000 + w * 10 + i}",
                               "A", "G", 1, None))
    return result


@pytest.fixture(scope="module")
def dataset():
    return generate(sites())


def by_category(dataset, category):
    return [t for t in dataset.truth if t["category"] == category]


def test_generator_is_deterministic_and_labelled(dataset):
    again = generate(sites())
    assert json.dumps([again.rows, again.truth]) == json.dumps([dataset.rows, dataset.truth])
    assert dataset.summary["label"] == generator.SYNTHETIC_LABEL == "SYNTHETIC VALIDATION DATA — NOT REAL BIOLOGICAL DATA"
    assert generate(sites(), SyntheticConfig(seed=1)).rows != dataset.rows


def test_input_rows_carry_no_truth_information(dataset):
    assert set(dataset.rows[0]) == set(generator.INPUT_COLUMNS)
    assert not set(generator.INPUT_COLUMNS) & {c for c in generator.TRUTH_COLUMNS if c.startswith("expected")}


def test_source_row_ids_follow_input_order(dataset):
    for t in dataset.truth:
        row = dataset.rows[int(t["source_row_id"].split("-")[1]) - 1]
        assert (row["CHR"], row["BP"], row["A1"], row["BETA"]) == (
            t["input_chromosome"], t["input_position"], t["input_effect_allele"], t["input_beta"])


def test_swap_expectations_follow_documented_semantics(dataset):
    for t in by_category(dataset, "allele_swap"):
        assert (t["input_effect_allele"], t["input_other_allele"]) == (t["reference_ref"], t["reference_alt"])
        assert (t["expected_effect_allele"], t["expected_other_allele"]) == (t["reference_alt"], t["reference_ref"])
        assert math.isclose(float(t["expected_beta"]), -float(t["input_beta"]), rel_tol=1e-6)
        assert math.isclose(float(t["expected_odds_ratio"]), 1 / float(t["input_odds_ratio"]), rel_tol=1e-9)
        assert math.isclose(float(t["expected_eaf"]), 1 - float(t["input_eaf"]), abs_tol=1e-9)


def test_complement_keeps_statistics(dataset):
    for t in by_category(dataset, "strand_complement"):
        assert t["input_effect_allele"] == COMPLEMENT[t["reference_alt"]]
        assert (t["expected_beta"], t["expected_eaf"]) == (t["input_beta"], t["input_eaf"])


def test_reference_mismatch_alleles_exclude_ref_and_its_complement(dataset):
    for t in by_category(dataset, "reference_mismatch"):
        alleles = {t["input_effect_allele"], t["input_other_allele"]}
        assert not alleles & {t["reference_ref"], COMPLEMENT[t["reference_ref"]]}
        assert t["expected_disposition"] == "REVIEW" and t["expected_classification"] == "REFERENCE_MISMATCH"


def test_palindromic_and_duplicate_cases_are_reviewed(dataset):
    for t in by_category(dataset, "palindromic_at") + by_category(dataset, "palindromic_cg"):
        assert frozenset((t["input_effect_allele"], t["input_other_allele"])) in generator.PALINDROMIC
        assert t["expected_disposition"] == "REVIEW"
    duplicates = by_category(dataset, "duplicate_pair")
    assert len(duplicates) == 10 and {t["expected_review_buckets"] for t in duplicates} == {"review_duplicate_variant"}


def test_exclusion_cases_can_be_omitted_explicitly():
    omitted = generate(sites(), SyntheticConfig(plant_exclusion_cases=False))
    assert not {"missing_se", "invalid_pvalue"} & {t["category"] for t in omitted.truth}
    assert omitted.summary["config"]["plant_exclusion_cases"] is False


def _observed(t: dict[str, str]) -> dict[str, str]:
    """An H1 row exactly matching the truth (as a perfect harmoniser would write it)."""
    passed = t["expected_disposition"] == "PASS"
    return {
        "source_row_id": t["source_row_id"], "reference_alignment_status": t["expected_classification"],
        "allele_transformation": t["expected_transformation"], "effect_allele": t["expected_effect_allele"],
        "other_allele": t["expected_other_allele"], "beta": t["expected_beta"], "odds_ratio": t["expected_odds_ratio"],
        "effect_allele_frequency": t["expected_eaf"], "pvalue": t["expected_pvalue"],
        "qc_passes_filter": "true" if passed else "false",
        "qc_dropped_reason": t["expected_reason_tokens"] or "NA",
        "review_buckets": t["expected_review_buckets"] or "NA", "dbsnp_review_status": "none",
        "canonical_rsid": t["expected_canonical_rsid"], "dbsnp_rsid_match_status": t["expected_rsid_status"],
    }


def test_evaluator_scores_a_perfect_output_as_fully_correct(dataset):
    h1 = [_observed(t) for t in dataset.truth]
    h2 = {t["source_row_id"] for t in dataset.truth if t["expected_disposition"] == "PASS"}
    derived = [{"source_row_id": t["source_row_id"], "pos": t["expected_grch38_position"]} for t in dataset.truth]
    checks, metrics = evaluate(dataset.truth, h1, h2, derived)
    assert metrics["checks_failed"] == 0 and all(c["incorrect"] == 0 for c in metrics["categories"])


def test_evaluator_isolates_the_failing_category(dataset):
    h1 = [_observed(t) for t in dataset.truth]
    target = by_category(dataset, "allele_swap")[0]
    for row in h1:
        if row["source_row_id"] == target["source_row_id"]:
            row["beta"] = target["input_beta"]  # sign flip not applied
    h2 = {t["source_row_id"] for t in dataset.truth if t["expected_disposition"] == "PASS"}
    _, metrics = evaluate(dataset.truth, h1, h2, None)
    failing = {c["category"]: c["incorrect"] for c in metrics["categories"]}
    assert failing["beta sign flips"] == 1
    assert failing["odds-ratio reciprocal transformations"] == 0 and failing["classification (reference alignment status)"] == 0


def test_missing_h1_row_fails_every_category_it_belongs_to(dataset):
    h1 = [_observed(t) for t in dataset.truth][1:]
    _, metrics = evaluate(dataset.truth, h1, set(), None)
    assert metrics["check_failures_by_type"]["present_in_h1"] == 1


def test_plots_are_deterministic_escaped_and_standalone():
    svg = plots.manhattan([(1, 100, 1e-9), (2, 50, 0.5)], title="<script>x</script>", desc="d")
    assert svg == plots.manhattan([(2, 50, 0.5), (1, 100, 1e-9)], title="<script>x</script>", desc="d")
    assert "<script>" not in svg and "&lt;script&gt;" in svg
    for text in (svg, plots.qq([0.1, 0.5, 1e-6], title="q", desc="d"),
                 plots.histogram([0.1, 0.2], bins=4, value_range=(0, 1), title="h", xlabel="x", desc="d")):
        assert "href" not in text and "http://" not in text.replace("http://www.w3.org/2000/svg", "")


def test_histogram_counts_every_in_range_value():
    svg = plots.histogram([0.0, 0.5, 1.0], bins=2, value_range=(0.0, 1.0), title="h", xlabel="x", desc="d")
    assert svg.count("<title>1</title>") == 1 and svg.count("<title>2</title>") == 1


def test_plink_panel_encoding(tmp_path):
    panel = sites()[:12]
    references.write_plink_panel(tmp_path / "p", panel, seed=3)
    data = (tmp_path / "p.bed").read_bytes()
    assert data[:3] == bytes([0x6C, 0x1B, 0x01])
    assert len(data) == 3 + len(panel) * math.ceil(references.PANEL_INDIVIDUALS / 4)
    bim = (tmp_path / "p.bim").read_text().splitlines()
    assert bim[0].split("\t")[4:] == [sorted(panel, key=lambda s: (int(s.chr), s.pos))[0].alt,
                                      sorted(panel, key=lambda s: (int(s.chr), s.pos))[0].ref]


def test_synthetic_genes_cover_every_signal_window():
    genes = references.synthetic_genes(sites())
    assert all(g["gene_symbol"].startswith("SYNGENE") for g in genes)
    signal_leads = [s for s in sites() if s.region.startswith("signal_")][4::9]
    assert all(any(g["start"] <= s.pos <= g["end"] for g in genes) for s in signal_leads)


def _policy(**kw):
    return EvidenceTargetPolicyV1(policy_id="p", policy_version="1", top_n=2, symbol_field="gene_symbol",
                                  rank_field="rank", query_template="{gene} {phenotype}", max_results_per_source=5, **kw)


def test_targets_follow_the_tool_rank(tmp_path):
    path = tmp_path / "rank.tsv"
    path.write_text("gene_symbol\trank\tevidence_tier\nB\t2\tt2\nA\t1\tt1\nC\t1\tt1\n", encoding="utf-8")
    selected, _ = select_evidence_targets(path, _policy())
    assert [(t["gene"], t["tool_rank"]) for t in selected] == [("A", 1), ("C", 1)]


def test_invalid_rank_fails_closed(tmp_path):
    path = tmp_path / "rank.tsv"
    path.write_text("gene_symbol\trank\nA\tfirst\n", encoding="utf-8")
    with pytest.raises(EvidenceInputError):
        select_evidence_targets(path, _policy())


def test_truth_isolation_detects_a_leak(tmp_path):
    out, run = tmp_path / "out", tmp_path / "out" / "store" / "r"
    (out / "input").mkdir(parents=True)
    run.mkdir(parents=True)
    truth = out / "truth" / "truth_set.tsv"
    truth.parent.mkdir()
    truth.write_text("x\n", encoding="utf-8")
    assert _truth_isolated(out, run, truth, "a" * 64)["verified"]
    (run / "state.json").write_text(json.dumps({"note": str(truth)}), encoding="utf-8")
    assert not _truth_isolated(out, run, truth, "a" * 64)["verified"]


def test_written_truth_round_trips(tmp_path, dataset):
    generator.write_tsv(tmp_path / "truth.tsv", dataset.truth, generator.TRUTH_COLUMNS)
    with (tmp_path / "truth.tsv").open() as handle:
        assert list(csv.DictReader(handle, delimiter="\t")) == dataset.truth
