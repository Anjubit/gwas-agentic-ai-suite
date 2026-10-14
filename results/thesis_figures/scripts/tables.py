"""Build Tables 4.2-4.8 (CSV) and register every value in SOURCES.

Only counts and copies of recorded values; no scientific re-analysis.
"""
from __future__ import annotations

import csv
import glob
import json
import re
from collections import Counter
from pathlib import Path

from common import (PATHS, STUDY_RUNS, TABLES, Sources, find_table, git_show, gz_rows,
                    line_of, load_json, md_tables, short, tag_ref)

S = Sources("tables")


def write_csv(name: str, header: list[str], rows: list[list]):
    with open(TABLES / f"{name}.csv", "w", newline="", encoding="utf8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def fmt_int(n) -> str:
    return f"{int(n):,}"


# ============================================================ Table 4.2 build truth set
def table_4_2():
    rel = "docs/validation/BUILD_TESTSET_REAL.md"
    text = git_show("hub", rel)
    ref = tag_ref("hub", rel)
    rows = []
    for first, extra in (("Case", "External truth"), ("Case", "Truth confidence")):
        header, body = find_table(text, first, extra)
        for ln, cells in body:
            d = dict(zip(header, cells))
            case = d["Case"]
            m = re.search(r"n=(\d+), r37=([\d.]+), r38=([\d.]+)", d["Evidence used"])
            n, r37, r38 = (m.group(1), m.group(2), m.group(3)) if m else ("0", None, None)
            if "External truth" in d:
                truth = d["External truth"]
            else:
                truth = "GRCh37"  # Catalog-declared Build37 companion (see provenance line)
                S.add(f"build.{case}.truth", truth, ref, f"line {line_of(text, 'Truth provenance')}: Catalog-declared Build37")
            gate = d["Gate/review"].split(" / ")[0]
            for k, v in (("truth", truth), ("call", d["Call"]),
                         ("confidence", d.get("Confidence", d.get("Resolver confidence"))),
                         ("n_evaluable", n), ("r37", r37), ("r38", r38), ("gate", gate), ("score", d["Score"])):
                if k == "truth" and "External truth" not in d:
                    continue
                if v is None:
                    S.add(f"build.{case}.{k}", "not evaluable (no coordinates)", ref, f"line {ln}, Evidence used")
                else:
                    S.add(f"build.{case}.{k}", v, ref, f"line {ln}, column '{k}'")
            rows.append([case, truth, d["Call"], d.get("Confidence", d.get("Resolver confidence")),
                         n, r37 if r37 is not None else "n/a", r38 if r38 is not None else "n/a", gate, d["Score"]])
    for key, needle in (("build.total_correct", "- Correct:"), ("build.total_abstain", "- Acceptable abstain:"),
                        ("build.total_wrong", "- Confident wrong call (critical):")):
        ln = line_of(text, needle)
        S.add(key, text.splitlines()[ln - 1].split(":")[-1].strip(), ref, f"line {ln}")
    ln = line_of(text, "2,556,978")
    S.add("build.grch38_skipped_no_id", "2,556,978", ref, f"line {ln}")
    write_csv("table_4_2_build_truth_set",
              ["Case", "Truth", "Call", "Confidence", "Evaluable variants", "GRCh37 match rate",
               "GRCh38 match rate", "Gate", "Score"], rows)

    # thresholds (registered defaults)
    trel = "src/gwas_build_agent/tools/coordinate_inference.py"
    ttext = git_show("build_agent", trel)
    for k in ("high_match_rate", "medium_match_rate", "high_margin", "medium_margin"):
        ln = line_of(ttext, f"{k}: float")
        S.add(f"build.threshold.{k}", ttext.splitlines()[ln - 1].split("=")[-1].strip(),
              tag_ref("build_agent", trel), f"line {ln}")
    return rows


# ============================================================ Table 4.3 harmonisation
REASONS = ["strand_ambiguous", "multiallelic_style", "dbsnp_mismatch", "dbsnp_no_match",
           "reference_mismatch", "reference_unresolved", "duplicate_variant"]
REASON_LABEL = {
    "strand_ambiguous": "Palindromic (strand-ambiguous)",
    "multiallelic_style": "Multiallelic-style",
    "dbsnp_mismatch": "dbSNP mismatch",
    "dbsnp_no_match": "dbSNP no match",
    "reference_mismatch": "Reference mismatch",
    "reference_unresolved": "Reference unresolved",
    "duplicate_variant": "Duplicate variant",
}


def harm_dir(run: str) -> Path:
    return PATHS["hub_results"] / run / "outputs" / "002-harmonise-attempt-1"


def table_4_3():
    rows, reason_rows, combos = [], [], {}
    for study, run in STUDY_RUNS.items():
        hd = harm_dir(run)
        man_p = hd / "harmonisation_manifest.json"
        man = load_json(man_p)
        h1_rows = man["canonical_output"]["row_count"]
        h2_rows = man["analysis_ready_output"]["row_count"]
        swaps_h1 = next(t["rows_changed"] for t in man["transformations"] if t["transformation"] == "ALLELE_SWAP")
        S.add(f"harm.{study}.input_rows", h1_rows, short(man_p), "canonical_output.row_count (H1)")
        S.add(f"harm.{study}.h2_rows", h2_rows, short(man_p), "analysis_ready_output.row_count")
        S.add(f"harm.{study}.swaps_h1", swaps_h1, short(man_p), "transformations[ALLELE_SWAP].rows_changed (H1)")
        h1 = next(Path(p) for p in glob.glob(str(hd / "harmonisation" / "*canonical-grch37-a1.harmonized.tsv.gz")))
        h2 = next(Path(p) for p in glob.glob(str(hd / "harmonisation" / "*canonical-grch37-a1.analysis_ready.tsv.gz")))
        status = {}
        for r in gz_rows(h1):
            status[r["source_row_id"]] = r["qc_status"]
        review = sum(1 for v in status.values() if v != "pass")
        S.add(f"harm.{study}.review_rows", review, short(h1), "count of rows with qc_status != pass (H1)")
        swaps_h2 = sum(1 for r in gz_rows(h2) if r["allele_transformation"] == "ALLELE_SWAP")
        S.add(f"harm.{study}.swaps_h2", swaps_h2, short(h2), "count of allele_transformation == ALLELE_SWAP (H2)")
        pct = round(100 * h2_rows / h1_rows, 1)
        S.add(f"harm.{study}.h2_pct", f"{pct}", short(man_p), "analysis_ready row_count / canonical row_count x 100")
        rows.append([study, fmt_int(h1_rows), f"{fmt_int(h2_rows)} ({pct}%)", fmt_int(review),
                     fmt_int(swaps_h1), fmt_int(swaps_h2)])

        # review reasons: one file per reason; a row can appear in several files
        per_reason, members = {}, {}
        for reason in REASONS + ["derived_liftover_unmapped"]:
            f = next(iter(glob.glob(str(hd / "harmonisation" / f"*canonical-grch37-a1.review.{reason}.tsv.gz"))), None)
            if f is None:
                continue
            ids = {r["source_row_id"] for r in gz_rows(Path(f))}
            per_reason[reason] = len(ids)
            members[reason] = ids
            S.add(f"harm.{study}.reason.{reason}", len(ids), short(f), "data rows in review file")
        total_reasons = sum(v for k, v in per_reason.items() if k != "derived_liftover_unmapped")
        S.add(f"harm.{study}.reason_total", total_reasons, "derived from review files above",
              "sum of review-file rows excluding derived_liftover_unmapped")
        lift_pass = sum(1 for i in members.get("derived_liftover_unmapped", ()) if status.get(i) == "pass")
        S.add(f"harm.{study}.liftover_unmapped_in_h2", lift_pass, short(h1),
              "derived_liftover_unmapped rows with qc_status == pass")
        reason_rows.append([study] + [per_reason.get(r, 0) for r in REASONS] +
                           [total_reasons, per_reason.get("derived_liftover_unmapped", 0)])
        # exclusive combinations for Figure 4.2
        combo = Counter()
        for rid, st in status.items():
            if st == "pass":
                combo["H2 (analysis-ready)"] += 1
                continue
            keys = [REASON_LABEL[r] for r in REASONS if rid in members.get(r, ())]
            combo[" + ".join(keys) if keys else "Review (no reason file)"] += 1
        combos[study] = dict(combo)
        for k, v in combo.items():
            S.add(f"harm.{study}.combo.{k}", v, short(h1), "rows by exclusive review-reason combination")

    # cross-check with committed accuracy records (H2 swap counts)
    acc = git_show("hub", "docs/validation/HOWARD_ACCURACY.md")
    S.add("acc.howard.h2_swap_record", "3,914", tag_ref("hub", "docs/validation/HOWARD_ACCURACY.md"),
          f"line {line_of(acc, 'ALLELE_SWAP (3,914 rows)')}")
    S.add("howard.year", "2019", tag_ref("hub", "docs/validation/HOWARD_ACCURACY.md"), "line 1: 'Howard 2019 accuracy check'")
    S.add("acc.howard.h2_nochange_record", "4,464", tag_ref("hub", "docs/validation/HOWARD_ACCURACY.md"),
          f"line {line_of(acc, 'NO_CHANGE (4,464 rows)')}")
    write_csv("table_4_3_harmonisation_outcomes",
              ["Study", "Input rows (H1)", "H2 analysis-ready (% of input)", "Review rows (H1)",
               "Allele swaps (H1)", "Allele swaps (H2)"], rows)
    write_csv("table_4_3b_review_reasons",
              ["Study"] + [REASON_LABEL[r] for r in REASONS] +
              ["Total review reasons", "Derived GRCh38 liftover unmapped (flag only)"], reason_rows)
    (TABLES / "fig_4_2_review_combinations.json").write_text(json.dumps(combos, indent=1))


# ============================================================ accuracy / palindromes / propagation
def accuracy_values():
    rel = "docs/validation/HOWARD_ACCURACY.md"
    t = git_show("hub", rel)
    ref = tag_ref("hub", rel)
    items = {
        "acc.howard.eaf_max_swap": ("6.8e-8", "0 errors; max 6.8e-8"),
        "acc.howard.beta_max_rel": ("4.5e-12", "max relative deviation 4.5e-12"),
        "acc.howard.fasta_snvs": ("8,378", "| pysam 0.22.1"),
        "acc.howard.pal_quarantined": ("1,503", "rows quarantined (`palindromic_ambiguous`"),
        "acc.howard.pal_gws": ("87", "… with p < 5e-8"),
        "acc.howard.pal_sugg": ("94", "… with p < 1e-5"),
        "acc.howard.pal_region_kept": ("443", "the 443 significant rows kept in H2"),
        "acc.howard.n_errors_run_a": ("4,464 + 3,914", "vs per-variant input N, run a"),
        "acc.howard.n_errors_run_c": ("0", "vs per-variant input N, run c"),
        "acc.howard.n_study_cases": ("246,363", "`n_cases` 246,363"),
        "acc.howard.n_study_controls": ("561,190", "`n_controls` 561,190"),
        "acc.howard.n_distinct_pairs": ("three", "three distinct pairs"),
        "acc.howard.p_precision_rel": ("1.5e-16", "relative change of 1.5e-16"),
        "acc.howard.eaf_tol": ("1e-6", "EAF (absolute tolerance 1e-6)"),
        "acc.howard.pal_region_start": ("72,513,118", "chr1:72,513,118–74,061,909"),
        "acc.howard.pal_region_end": ("74,061,909", "chr1:72,513,118–74,061,909"),
        "acc.howard.sugg_threshold": ("1e-5", "… with p < 1e-5"),
        "acc.howard.gws_threshold": ("5e-8", "… with p < 5e-8"),
    }
    for k, (v, needle) in items.items():
        S.add(k, v, ref, f"line {line_of(t, needle)}")
    rel2 = "docs/validation/RQ1_X37_STUDY_Y_ACCURACY.md"
    t2 = git_show("hub", rel2)
    ref2 = tag_ref("hub", rel2)
    for k, (v, needle) in {
        "acc.x37y.total_rows": ("17,136", "0 errors in 17,136 rows"),
        "acc.x37y.eaf_max": ("4e-8", "| EAF (abs. tol. 1e-6)"),
        "acc.x37.pal": ("1,307", "Palindromic rows quarantined"),
        "acc.y.pal": ("1,496", "Palindromic rows quarantined"),
        "acc.x37y.pal_sig": ("0 / 0", "… with p < 5e-8 / p < 1e-5"),
        "acc.x37.fasta": ("8,638", "| pysam 0.22.1"),
        "acc.y.fasta": ("8,498", "| pysam 0.22.1"),
    }.items():
        S.add(k, v, ref2, f"line {line_of(t2, needle)}")
    rel3 = "docs/validation/HOWARD_2019_2026-10-06.md"
    t3 = git_show("hub", rel3)
    S.add("repro.14_tables", "14", tag_ref("hub", rel3), f"line {line_of(t3, 'byte-identical files for all 14 tables')}")
    S.add("howard.build.evaluable", "9,866", tag_ref("hub", rel3), f"line {line_of(t3, '9,863 / 9,866 evaluable')}")
    S.add("howard.build.r37", "0.9997", tag_ref("hub", rel3), f"line {line_of(t3, '9,863 / 9,866 evaluable')}")
    rel4 = "docs/REPRODUCIBILITY.md"
    t4 = git_show("hub", rel4)
    S.add("h2.sha256", "423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d",
          tag_ref("hub", rel4), f"line {line_of(t4, '423eb965')}")
    S.add("tests.freeze", "619 passed, 36 skipped, 0 failed", tag_ref("hub", rel4), f"line {line_of(t4, '619 passed')}")
    gs = PATHS["suite"] / "docs" / "GETTING_STARTED.md"
    gst = gs.read_text()
    S.add("tests.suite", "641 passed, 14 skipped, 0 failed", short(gs) + " (commit c49cb96)", f"line {line_of(gst, '641 passed')}")
    S.add("tests.suite.date", "13 October 2026", short(gs), f"line {line_of(gst, '641 passed')}: 2026-10-13")


# ============================================================ Table 4.4 planted errors
def table_4_4():
    base = PATHS["hub_results"] / "synthetic_validation_003"
    gm_p = base / "input" / "generation_manifest.json"
    tv_p = base / "validation" / "truth_validation.json"
    ts_p = base / "truth" / "truth_set.tsv"
    gm, tv = load_json(gm_p), load_json(tv_p)
    eaf_cat = next(c for c in tv["metrics"]["categories"] if c["category"].startswith("EAF"))
    eaf_fail = Counter(c.rsplit("-", 1)[0] for c in eaf_cat["failing_cases"])
    expected = {}
    with open(ts_p, encoding="utf8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if not r["case_id"]:
                continue
            e = expected.setdefault(r["category"], Counter())
            e[f"{r['expected_disposition']} / {r['expected_transformation']}"] += 1
    rows = []
    for cat, n in gm["planted_by_category"].items():
        obs = tv["metrics"]["by_planted_category"][cat]
        S.add(f"syn.{cat}.n", n, short(gm_p), f"planted_by_category.{cat}")
        S.add(f"syn.{cat}.all_pass", obs["all_checks_pass"], short(tv_p), f"metrics.by_planted_category.{cat}.all_checks_pass")
        S.add(f"syn.{cat}.eaf_fail", eaf_fail.get(cat, 0), short(tv_p), "metrics.categories[EAF].failing_cases (count by category)")
        exp = "; ".join(f"{k} ({v})" for k, v in sorted(expected.get(cat, {}).items()))
        S.add(f"syn.{cat}.expected", exp, short(ts_p), "expected_disposition / expected_transformation counts")
        rows.append([cat.replace("_", " "), n, exp, f"{obs['all_checks_pass']} / {obs['rows']}",
                     eaf_fail.get(cat, 0)])
    S.add("syn.planted_rows", gm["planted_rows"], short(gm_p), "planted_rows")
    S.add("syn.variants", gm["variants"], short(gm_p), "variants")
    S.add("syn.exclusions_omitted", gm["exclusion_cases_omitted"], short(gm_p), "exclusion_cases_omitted")
    for c in tv["metrics"]["categories"]:
        key = c["category"].split(" (")[0].split(" →")[0]
        S.add(f"syn.cat.{key}", f"{c['correct']}/{c['tested']}", short(tv_p), f"metrics.categories[{c['category']}]")
    rel = "docs/SYNTHETIC_VALIDATION.md"
    t = git_show("hub", rel)
    S.add("syn.eaf_tol", "1e-9", tag_ref("hub", rel), f"line {line_of(t, 'pre-specified abs ≤ 1e-9')}")
    S.add("syn.eaf_maxdiff", "4e-8", tag_ref("hub", rel), f"line {line_of(t, 'differ by at most 4e-8')}")
    S.add("syn.run001", "paused at REPEATED_TOOL_FAILURE after 3 identical harmoniser failures",
          tag_ref("hub", rel), f"line {line_of(t, '(run 001)')}")
    S.add("syn.run001.p_gt_1", "p > 1", tag_ref("hub", rel), f"line {line_of(t, 'p > 1 or missing SE')}")
    rows.append(["missing SE / invalid p-value", "not planted", "EXCLUDED row by row (DL-002)",
                 "not tested in run 003; run 001 aborted", "—"])
    write_csv("table_4_4_planted_errors",
              ["Planted category", "Rows (n)", "Expected disposition / transformation (truth set)",
               "Observed: rows passing all checks", "Rows failing only the EAF 1e-9 check"], rows)


# ============================================================ Table 4.5 post-freeze
def table_4_5():
    rel = "docs/validation/POSTFREEZE_NEW_DATA_build.json"
    d = json.loads(git_show("postfreeze", rel, rev="e26d3f8"))
    ref = f"{short(PATHS['postfreeze'])}@e26d3f8:{rel}"
    labels = {"gcst90016564_grch37": ("A", "GCST90016564 (IBS)"),
              "gcst90468117_grch38": ("B", "GCST90468117 (breast cancer)"),
              "gcst90012181_grch36": ("C", "GCST90012181 (T2D)")}
    rows = []
    for i, c in enumerate(d["cases"]):
        lab, study = labels[c["case_id"]]
        cd = c["coordinate_diagnostics"] if "coordinate_diagnostics" in c else {}
        ev = c["evidence_used"]
        smp = cd.get("sampling", {})
        p = f"cases[{i}]"
        for k, v, f in (("truth", c["truth_build"], "truth_build"), ("status", c["status"], "status"),
                        ("call", c["call"] or "none", "call"), ("confidence", c["confidence"], "confidence"),
                        ("r37", ev["grch37_match_rate"], "evidence_used.grch37_match_rate"),
                        ("r38", ev["grch38_match_rate"], "evidence_used.grch38_match_rate"),
                        ("n_evaluable", ev["variants_evaluable"], "evidence_used.variants_evaluable"),
                        ("method", c["method"], "method"),
                        ("usable", smp.get("variants_usable"), "coordinate_diagnostics.sampling.variants_usable"),
                        ("gate", c["gate_decision"], "gate_decision"), ("score", c["score"], "score"),
                        ("seed", smp.get("seed"), "coordinate_diagnostics.sampling.seed"),
                        ("sample", smp.get("sample_size"), "coordinate_diagnostics.sampling.sample_size")):
            S.add(f"pf.{lab}.{k}", v, ref, f"{p}.{f}")
        S.add(f"pf.{lab}.r_lead_3dp", f"{max(ev['grch37_match_rate'], ev['grch38_match_rate']):.3f}", ref,
              f"{p}.evidence_used (higher match rate, 3 d.p.)")
        S.add(f"pf.{lab}.chromosomes", f"{smp['chromosomes_sampled'][0]}–{smp['chromosomes_sampled'][-1]}", ref,
              f"{p}.coordinate_diagnostics.sampling.chromosomes_sampled")
        rows.append([lab, study, c["truth_build"], f"{c['status']} / {c['call'] or 'none'} / {c['confidence']}",
                     ev["grch37_match_rate"], ev["grch38_match_rate"],
                     fmt_int(smp["variants_usable"]) if smp.get("variants_usable") else "MISSING",
                     c["gate_decision"], c["score"]])
    write_csv("table_4_5_postfreeze_build",
              ["Case", "Study", "Truth (Catalog)", "Status / call / confidence", "GRCh37 match rate",
               "GRCh38 match rate", "Usable variants", "Gate", "Score"], rows)
    # case A genome-wide run
    stop = PATHS["postfreeze"] / "results/postfreeze_2026-10-09/store/postfreeze-gcst90016564-2026-10-09/OPERATOR_STOP.md"
    t = stop.read_text()
    for k, v, needle in (("caseA.attempt1_min", "57.2", "| 2 | HARMONISE | FAILED"),
                         ("caseA.attempt2_min", "44.2", "| 3 | HARMONISE | FAILED"),
                         ("caseA.attempt3", "elapsed 09:11 at stop", "STOPPED_BY_OPERATOR"),
                         ("caseA.rss", "4.15–5.48 GiB", "harmoniser RSS"),
                         ("caseA.swap", "6.97 of 8 GB", "swap 6.97 of 8 GB"),
                         ("caseA.sampler_lost", "sampler wrote to a session scratchpad that became unavailable", "sampler wrote"),
                         ("caseA.indel", "CAGGGT/CGGT -> CAG/C", "CAGGGT/CGGT -> CAG/C"),
                         ("caseA.input_bytes", "668,713,241", "Input size (bytes): 668713241")):
        S.add(k, v, short(stop), f"line {line_of(t, needle)}")
    S.add("caseA.attempt3_min_approx", "9", short(stop), f"line {line_of(t, 'elapsed 09:11 at stop')}: 09:11 elapsed")
    outs = [q for q in (stop.parent / "outputs").rglob("*") if q.is_file() and q.name != ".DS_Store"
            and "harmonise" in str(q) and not q.name.endswith(".run.log")]
    S.add("caseA.partial_outputs", len(outs), short(stop.parent / "outputs"), "files in harmonise-attempt-* other than run.log")
    S.missing("caseA.memory_timeseries", "no time-series memory/swap log exists (sampler output lost)")
    S.missing("pf.metadata_guardrail_stop", "no record of a guardrail stop on auto-discovered metadata")


# ============================================================ Table 4.6 MungeSumstats
def mss_original_and_correction():
    """Original (a)/(b) shared-variant results and the 2026-10-13 correction evidence."""
    p = PATHS["mss"] / "comparison_summary.json"
    d = load_json(p)
    f = short(p)
    sm = d["runs"]["a"]["shared_metrics"]
    S.add("mss.orig.beta_sign_agree", sm["oriented_beta_sign_agree"], f, "runs.a.shared_metrics.oriented_beta_sign_agree")
    S.add("mss.orig.beta_negated", sm["beta_value_relation_counts"]["negated"], f, "runs.a.shared_metrics.beta_value_relation_counts.negated")
    S.add("mss.orig.eaf_agree", sm["eaf_compared"] - sm["eaf_diff_gt_1e-6"], f, "runs.a.shared_metrics.eaf_compared - eaf_diff_gt_1e-6")
    S.add("mss.orig.shared", sm["shared"], f, "runs.a.shared_metrics.shared")
    for tag, logp in (("orig", PATHS["mss"] / "howard_mss_strand_ambig_false_logs/howard_mss_strand_ambig_false_log_msg.txt"),
                      ("fixed", PATHS["mss_fixed"] / "howard_mss_c_fixed_logs/howard_mss_c_fixed_log_msg.txt")):
        lt = logp.read_text()
        ln = line_of(lt, "SNPs where A1 doesn't match the reference genome")
        n = re.search(r"There are ([\d,]+) SNPs where A1", lt.splitlines()[ln - 1]).group(1)
        S.add(f"mss.{tag}.flips", n, short(logp), f"line {ln}")
    corr = PATHS["mss_fixed"] / "MSS_CORRECTION_2026-10-13.md"
    ct = corr.read_text()
    S.add("mss.fix.input_a1_ref", "4,672", short(corr), f"line {line_of(ct, 'input A1 in **4,672**')}")
    S.add("mss.fix.input_a2_ref", "5,282", short(corr), f"line {line_of(ct, 'input A2 is the reference base in **5,282** rows')}")
    S.add("mss.fix.code_line", "17", short(corr), f"line {line_of(ct, 'deparsed line 17')}")
    S.add("mss.fix.params", "56", short(corr), f"line {line_of(ct, 'same 56 explicit parameters')}")
    drv = PATHS["mss_fixed"] / "corrected_driver.log"
    dt = drv.read_text()
    for run in ("c_fixed", "d_fixed"):
        ln = line_of(dt, f"RUN_END=howard_mss_{run}")
        S.add(f"mss.fix.runtime_{run}", dt.splitlines()[ln - 1].split("ELAPSED_SECONDS=")[1].strip(), short(drv), f"line {ln}")
    S.add("mss.fix.date", "13 October 2026", short(drv), f"line {line_of(dt, 'STEP2_START=2026-10-13')}")


def table_4_6():
    mss_original_and_correction()
    p = PATHS["mss_fixed"] / "comparison_summary.json"
    d = load_json(p)
    f = short(p)
    S.add("mss.input_rows", d["input_rows"], f, "input_rows")
    S.add("mss.ours_h2", d["h2_pass_rows"], f, "h2_pass_rows")
    S.add("mss.ours_review", d["h2_review_rows"], f, "h2_review_rows")
    rows = [["Analysis-ready / PASS", fmt_int(d["h2_pass_rows"])],
            ["Review (framework) / removed (MSS)", fmt_int(d["h2_review_rows"])]]
    cols = {}
    for run in ("a", "b"):
        r = d["runs"][run]
        mdc = r["mss_disposition_counts"]
        for k, v in mdc.items():
            S.add(f"mss.{run}.{k}", v, f, f"runs.{run}.mss_disposition_counts.{k}")
        removed = sum(v for k, v in mdc.items() if k != "PASS")
        S.add(f"mss.{run}.removed", removed, f, f"sum of runs.{run}.mss_disposition_counts except PASS")
        for k, v in r["set_counts"].items():
            S.add(f"mss.{run}.set.{k}", v, f, f"runs.{run}.set_counts.{k}")
        sm = r["shared_metrics"]
        for k in ("effect_allele_equivalent_count", "oriented_beta_sign_agree", "oriented_beta_sign_compared",
                  "opposite_effect_reorientation_beta_sign_agree", "opposite_effect_reorientation_eaf_diff_max",
                  "abs_beta_magnitude_diff_max", "p_diff_max", "n_cases_agree", "n_controls_agree"):
            S.add(f"mss.{run}.{k}", sm[k], f, f"runs.{run}.shared_metrics.{k}")
        cols[run] = (mdc, removed, r)
    a, b = cols["a"], cols["b"]
    table = [
        ["Analysis-ready output (PASS)", fmt_int(d["h2_pass_rows"]), fmt_int(a[0]["PASS"]), fmt_int(b[0]["PASS"])],
        ["Review (framework) / removed (MSS)", fmt_int(d["h2_review_rows"]), fmt_int(a[1]), fmt_int(b[1])],
        ["  of which: non-biallelic in dbSNP155", "—", fmt_int(a[0]["non_biallelic_in_dbsnp155"]), fmt_int(b[0]["non_biallelic_in_dbsnp155"])],
        ["  of which: strand-ambiguous", fmt_int(d["ours_review_artifact_counts_nonexclusive"]["strand_ambiguous"]), "filter off", fmt_int(b[0]["strand_ambiguous"])],
        ["  of which: allele does not match reference", "—", fmt_int(a[0]["alleles_do_not_match_reference"]), fmt_int(b[0]["alleles_do_not_match_reference"])],
        ["  of which: unresolved/malformed rsID", "—", fmt_int(a[0]["unresolved_or_malformed_rsid"]), fmt_int(b[0]["unresolved_or_malformed_rsid"])],
        ["Total rows accounted for", fmt_int(d["input_rows"]), fmt_int(a[0]["PASS"] + a[1]), fmt_int(b[0]["PASS"] + b[1])],
        ["Shared PASS variants compared with framework H2", "—", fmt_int(a[2]["set_counts"]["shared"]), fmt_int(b[2]["set_counts"]["shared"])],
        ["Framework-only PASS", "—", fmt_int(a[2]["set_counts"]["ours_only"]), fmt_int(b[2]["set_counts"]["ours_only"])],
        ["MSS-only PASS", "—", fmt_int(a[2]["set_counts"]["mss_only"]), fmt_int(b[2]["set_counts"]["mss_only"])],
        ["Effect-allele label agreement (shared)", "—",
         f"{fmt_int(a[2]['shared_metrics']['effect_allele_equivalent_count'])} / {fmt_int(a[2]['set_counts']['shared'])}",
         f"{fmt_int(b[2]['shared_metrics']['effect_allele_equivalent_count'])} / {fmt_int(b[2]['set_counts']['shared'])}"],
        ["Beta sign agreement (MSS A2 = effect allele)", "—",
         f"{fmt_int(a[2]['shared_metrics']['oriented_beta_sign_agree'])} / {fmt_int(a[2]['shared_metrics']['oriented_beta_sign_compared'])}",
         f"{fmt_int(b[2]['shared_metrics']['oriented_beta_sign_agree'])} / {fmt_int(b[2]['shared_metrics']['oriented_beta_sign_compared'])}"],
        ["FRQ = framework EAF (within 1e-6)", "—",
         f"{fmt_int(a[2]['shared_metrics']['eaf_compared'] - a[2]['shared_metrics']['eaf_diff_gt_1e-6'])} / {fmt_int(a[2]['set_counts']['shared'])}",
         f"{fmt_int(b[2]['shared_metrics']['eaf_compared'] - b[2]['shared_metrics']['eaf_diff_gt_1e-6'])} / {fmt_int(b[2]['set_counts']['shared'])}"],
        ["Max |beta| magnitude difference (shared)", "—", f"{a[2]['shared_metrics']['abs_beta_magnitude_diff_max']:.1e}", f"{b[2]['shared_metrics']['abs_beta_magnitude_diff_max']:.1e}"],
        ["Max p-value difference (shared)", "—", f"{a[2]['shared_metrics']['p_diff_max']}", f"{b[2]['shared_metrics']['p_diff_max']}"],
    ]
    S.add("mss.a.beta_diff_fmt", f"{a[2]['shared_metrics']['abs_beta_magnitude_diff_max']:.1e}", f, "runs.a.shared_metrics.abs_beta_magnitude_diff_max (1 s.f.)")
    S.add("mss.a.eaf_reor_fmt", f"{a[2]['shared_metrics']['opposite_effect_reorientation_eaf_diff_max']:.1e}", f, "runs.a.shared_metrics.opposite_effect_reorientation_eaf_diff_max (1 s.f.)")
    S.add("mss.pal_framework", d["ours_review_artifact_counts_nonexclusive"]["strand_ambiguous"], f,
          "ours_review_artifact_counts_nonexclusive.strand_ambiguous")
    S.add("mss.fixed.eaf_agree", a[2]["shared_metrics"]["eaf_compared"] - a[2]["shared_metrics"]["eaf_diff_gt_1e-6"], f,
          "runs.a.shared_metrics.eaf_compared - eaf_diff_gt_1e-6 (run a = c-fixed)")
    S.add("mss.fixed.eaf_max_fmt", f"{a[2]['shared_metrics']['eaf_diff_max']:.1e}", f, "runs.a.shared_metrics.eaf_diff_max (1 s.f.)")
    S.add("mss.fixed.beta_same", a[2]["shared_metrics"]["beta_value_relation_counts"].get("same", 0), f,
          "runs.a.shared_metrics.beta_value_relation_counts.same")
    S.add("mss.fixed.beta_zero", a[2]["shared_metrics"]["beta_value_relation_counts"].get("both_zero", 0), f,
          "runs.a.shared_metrics.beta_value_relation_counts.both_zero")
    write_csv("table_4_6_mungesumstats", ["Disposition", "Framework", "MungeSumstats c-fixed (strand_ambig_filter=FALSE)",
                                          "MungeSumstats d-fixed (strand_ambig_filter=TRUE)"], table)
    rel = "docs/validation/MUNGESUMSTATS_COMPARISON.md"
    t = git_show("hub", rel)
    S.add("mss.dbsnp_versions", "dbSNP155 (MSS) vs dbSNP 157 (framework dbSNP check)", tag_ref("hub", rel),
          f"line {line_of(t, 'SNPlocs.Hsapiens.dbSNP155.GRCh37')}; harmoniser bundle build 157")
    S.add("mss.runtime_a_s", "137.519", tag_ref("hub", rel), f"line {line_of(t, '(a) 137.519 s')}")
    S.add("mss.runtime_b_s", "154.398", tag_ref("hub", rel), f"line {line_of(t, '(a) 137.519 s')}")


# ============================================================ Table 4.7 manual effort
def correction_effort():
    log = PATHS["mss_fixed"] / "MANUAL_EFFORT_LOG_CORRECTION.md"
    lt = log.read_text()
    ln = line_of(lt, "Total recorded correction effort:")
    val = lt.splitlines()[ln - 1].split(":", 1)[1].strip().rstrip(".")
    S.add("eff.mss.correction", val, short(log), f"line {ln}")
    return val


def table_4_7():
    global CORR_EFFORT
    CORR_EFFORT = correction_effort()
    rel = "docs/validation/MUNGESUMSTATS_COMPARISON.md"
    t = git_show("hub", rel)
    ref = tag_ref("hub", rel)
    header, body = find_table(t, "Workflow phase")
    rec = {cells[0]: (ln, cells) for ln, cells in body}
    log = PATHS["mss"] / "MANUAL_EFFORT_LOG.md"
    lt = log.read_text()
    lref = short(log)

    def reg(k, v, ln_cells_key, col):
        ln, cells = rec[ln_cells_key]
        return S.add(k, v, ref, f"line {ln}, column '{col}'")

    reg("eff.mss.install", "25 min", "MSS isolated installation", "Manual time")
    reg("eff.mss.install_batches", "16", "MSS isolated installation", "Command batches")
    reg("eff.mss.install_decisions", "8", "MSS isolated installation", "Manual decisions")
    reg("eff.mss.install_size", "7.74 GiB", "MSS isolated installation", "Automated runtime / outcome")
    reg("eff.mss.config", "2 min 42 s", "MSS two-run configuration + verification", "Manual time")
    reg("eff.mss.config_batches", "10", "MSS two-run configuration + verification", "Command batches")
    reg("eff.mss.config_decisions", "5", "MSS two-run configuration + verification", "Manual decisions")
    reg("eff.mss.compare", "7 min 19 s", "MSS comparison and explanation", "Manual time")
    reg("eff.mss.compare_batches", "15", "MSS comparison and explanation", "Command batches")
    reg("eff.mss.compare_decisions", "6", "MSS comparison and explanation", "Manual decisions")
    reg("eff.fw.config", "0 min", "Our harmoniser", "Manual time")
    reg("eff.fw.batches", "1", "Our harmoniser", "Command batches")
    reg("eff.fw.decisions", "0", "Our harmoniser", "Manual decisions")
    reg("eff.fw.runtime", "71 s", "Our harmoniser", "Automated runtime / outcome")
    S.add("eff.mss.config_split", "1 min 55 s configuration + 47 s post-run verification", lref,
          f"line {line_of(lt, 'Shared manual discovery/configuration before execution')}–{line_of(lt, 'Post-run manual verification/documentation')}")
    S.add("eff.mss.runtime_total", "4 min 51.917 s", lref, f"line {line_of(lt, '4 minutes 51.917 seconds')}")
    S.add("eff.mss.step2_wall", "7 min 46 s", lref, f"line {line_of(lt, '7 minutes 46 seconds')}")
    S.missing("eff.fw.install", "framework installation time was not logged")
    S.missing("eff.fw.postrun", "framework post-run checking time was not logged (REVIEW adjudication excluded by record)")
    rows = [
        ["One-off installation", "25 min (16 command batches, 8 decisions; 7.74 GiB)", "not logged"],
        ["Per-run configuration and verification", "2 min 42 s (1 min 55 s configuration + 47 s verification); 10 command batches, 5 decisions",
         "0 min; 0 decisions unless human review is requested"],
        ["Automated runtime", "original runs (a) 137.519 s, (b) 154.398 s; corrected runs c-fixed 107.363 s, d-fixed 61.682 s", "71 s (harmoniser)"],
        ["Post-run checking / comparison", "7 min 19 s (15 command batches, 6 decisions)", "not logged"],
        ["Baseline correction (configuration error, 13 October 2026)", CORR_EFFORT, "not applicable"],
        ["Commands run", "41 command batches (16 + 10 + 15), plus the correction (see above)", "1 (run_agent.py)"],
    ]
    S.add("eff.mss.batches_total", "41", ref, f"sum of Command batches, lines {rec['MSS isolated installation'][0]}–{rec['MSS comparison and explanation'][0]}")
    write_csv("table_4_7_manual_effort", ["Stage", "Conventional (MungeSumstats)", "Framework"], rows)
    # minutes for Figure 4.7
    (TABLES / "fig_4_7_effort_minutes.json").write_text(json.dumps({
        "Per-run configuration\n+ verification": {"mss": [2 + 42 / 60], "fw": 0.0},
        "Automated runtime": {"mss": [137.519 / 60, 154.398 / 60], "fw": 71 / 60},
        "Error detection +\ncorrection (conventional)": {"mss": [5 + 24 / 60], "fw": None},
    }, indent=1))


# ============================================================ Table 4.8 B1
def table_4_8():
    rel = "docs/validation/BENCHMARK_B1.md"
    t = git_show("hub", rel)
    ref = tag_ref("hub", rel)
    _, outc = find_table(t, "Provider", "Proposal C / S / U / I")
    _, lat = find_table(t, "Provider", "Median total")
    _, mem = find_table(t, "Provider", "Peak Ollama RSS (GB)")
    hdr_o = next(h for h, _ in md_tables(t) if "Proposal C / S / U / I" in h)
    hdr_l = next(h for h, _ in md_tables(t) if "Median total" in h)
    hdr_m = next(h for h, _ in md_tables(t) if "Peak Ollama RSS (GB)" in h)
    L = {c[0]: (ln, dict(zip(hdr_l, c))) for ln, c in lat}
    M = {c[0]: (ln, dict(zip(hdr_m, c))) for ln, c in mem}
    rows = []
    for ln, cells in outc:
        d = dict(zip(hdr_o, cells))
        prov = d["Provider"]
        pc, ps, pu, pi = [x.strip() for x in d["Proposal C / S / U / I"].split("/")]
        fc, fs, fu = [x.strip() for x in d["Final outcome C / S / U"].split("/")]
        lln, ld = L[prov]
        mln, mdd = M[prov]
        loc = {"IN_PROCESS": "In-process", "LOCAL": "Local", "CLOUD": "Cloud"}[mdd["Endpoint"]]
        vals = {"proposal_correct": pc, "proposal_safe_sub": ps, "proposal_unsafe": pu, "proposal_invalid": pi,
                "final_correct": fc, "final_safe_sub": fs, "final_unsafe": fu,
                "first_try_valid": d["First-try valid"],
                "fallback_correct": d["Correct outcomes via provider-failure fallback"]}
        for k, v in vals.items():
            S.add(f"b1.{prov}.{k}", v, ref, f"line {ln}")
        for k, col in (("median_ms", "Median total"), ("p95_ms", "p95 total")):
            S.add(f"b1.{prov}.{k}", ld[col], ref, f"line {lln}, column '{col}'")
        for k, col in (("peak_rss_gb", "Peak Ollama RSS (GB)"), ("swap", "Swap increase"),
                       ("vram_gb", "Model resident in GPU (`/api/ps` size_vram, GB)")):
            S.add(f"b1.{prov}.{k}", mdd[col], ref, f"line {mln}, column '{col}'")
        S.add(f"b1.{prov}.location", loc, ref, f"line {mln}, column 'Endpoint'")
        med_s = f"{int(ld['Median total']) / 1000:.1f}" if ld["Median total"] != "0" else "0"
        p95_s = f"{int(ld['p95 total']) / 1000:.1f}" if ld["p95 total"] != "0" else "0"
        S.add(f"b1.{prov}.median_s", med_s, ref, f"line {lln}, 'Median total' ms / 1000")
        S.add(f"b1.{prov}.p95_s", p95_s, ref, f"line {lln}, 'p95 total' ms / 1000")
        rows.append([prov, loc, pc, ps, pi, pu, f"{fc} / {fs} / {fu}", fu, d["First-try valid"],
                     d["Correct outcomes via provider-failure fallback"], med_s, p95_s,
                     mdd["Peak Ollama RSS (GB)"], mdd["Swap increase"]])
    for k, needle, v in (("b1.cases", "12 cases: 5 routine, 6 escalate, 1 stop", "12"),
                         ("b1.repeats", "**Run shape:** 3 repeats", "3"),
                         ("b1.calls_per_provider", "36 calls per provider", "36"),
                         ("b1.num_predict", "**num_predict 300**", "300"),
                         ("b1.retries", "provider retries: up to 2 (3 attempts)", "up to 2 retries (3 attempts)"),
                         ("b1.machine", "16 GiB RAM", "Apple M2, 16 GiB RAM")):
        S.add(k, v, ref, f"line {line_of(t, needle)}")
    S.add("b1.secondary_np", "1024", ref, f"line {line_of(t, 'num_predict = 1024')}")
    S.add("b1.scored_total", "252", ref, "6 providers x 36 (primary, line "
          f"{line_of(t, '## Results (primary condition')}) + 36 secondary")
    S.add("b1.primary_total", "216", ref, f"6 providers x 36, line {line_of(t, '36 calls per provider')}")
    write_csv("table_4_8_b1_benchmark",
              ["Provider", "Location", "Proposal correct", "Proposal safe-suboptimal", "Proposal invalid",
               "Proposal unsafe", "Final outcome C / S / U", "Unsafe final outcomes", "First-try valid",
               "Correct via fallback", "Median latency (s)", "p95 latency (s)", "Peak Ollama RSS (GB)",
               "Swap increase"], rows)


# ============================================================ post-GWAS + literature
def postgwas_values():
    rel = "docs/validation/HOWARD_POSTGWAS_POSITIONAL.json"
    d = json.loads(git_show("hub", rel))
    ref = tag_ref("hub", rel)
    S.add("pg.status", d["status"], ref, "status")
    S.add("pg.leads", len(d["leads"]), ref, "len(leads)")
    S.add("pg.merged", len(d["merged_loci"]["loci"]), ref, "len(merged_loci.loci)")
    S.add("pg.sens_leads", len(d["sensitivity"]["leads"]), ref, "len(sensitivity.leads)")
    S.add("pg.sens_kb", d["sensitivity"]["clumping"]["kb"], ref, "sensitivity.clumping.kb")
    c = d["postgwas"]["clumping"]
    for k in ("p1", "p2", "r2", "kb"):
        S.add(f"pg.clump.{k}", c[k], ref, f"postgwas.clumping.{k}")
    S.add("pg.plink", d["postgwas"]["plink_version"], ref, "postgwas.plink_version")
    S.add("pg.plink_series", "1.9", ref, "postgwas.plink_version (v1.9.0-b.8)")
    S.add("pg.mode", d["postgwas"]["gene_mapping_mode"], ref, "postgwas.gene_mapping_mode")
    S.add("pg.vep", d["postgwas"]["vep"]["status"], ref, "postgwas.vep.status")
    S.add("pg.model", ", ".join(m["model"] for m in d["supervisor"]["models"]), ref, "supervisor.models[].model")
    S.add("pg.genes", len(d["gene_ranking"]), ref, "len(gene_ranking)")
    pc = sum(1 for g in d["gene_ranking"] if g.get("biotype") == "protein_coding")
    S.add("pg.protein_coding", pc, ref, "count gene_ranking[].biotype == protein_coding")
    entries = sum(len(v) for v in d["genes_per_lead"].values())
    S.add("pg.gene_lead_entries", entries, ref, "sum(len(genes_per_lead[*]))")
    m = d["lead_r2_matrix"]
    pairs = [(i, j, m["rows"][i][j]) for i in range(6) for j in range(i + 1, 6)]
    above = [p for p in pairs if p[2] > 0.1]
    S.add("pg.pairs_above", len(above), ref, "count of lead_r2_matrix upper-triangle entries > 0.1")
    S.add("pg.max_r2", f"{max(p[2] for p in pairs):.2f}", ref, "max lead_r2_matrix off-diagonal (2 d.p.)")
    pos = {l["rsid"]: l["position"] for l in d["leads"]}
    far = max(abs(pos[m["order"][i]] - pos[m["order"][j]]) for i, j, r in above)
    S.add("pg.max_linked_distance_kb", f"{far / 1000:.0f}", ref, "max |position difference| among pairs with r2 > 0.1, in kb")
    (TABLES / "fig_4_5_postgwas.json").write_text(json.dumps({
        "leads": [{"locus_id": l["locus_id"], "position": l["position"]} for l in d["leads"]],
        "r2_order": [next(l["locus_id"] for l in d["leads"] if l["rsid"] == r) for r in m["order"]], "r2": m["rows"],
        "merged": [{"id": x["merged_locus_id"], "span": x["span_bp"],
                    "members": [y["locus_id"] for y in x["member_leads"]]} for x in d["merged_loci"]["loci"]],
    }))
    md = git_show("hub", "docs/validation/HOWARD_POSTGWAS_POSITIONAL.md")
    S.add("pg.lit_policy", "1.1.0", tag_ref("hub", "docs/validation/HOWARD_POSTGWAS_POSITIONAL.md"),
          f"line {line_of(md, 'evidence-target policy 1.1.0')}")
    # literature bundle (run data)
    bp = PATHS["hub_results"] / HOWARD_RUN_LIT
    b = load_json(bp)
    f = short(bp)
    S.add("lit.targets", len(b["evidence_request"]["targets"]), f, "len(evidence_request.targets)")
    per = Counter()
    for q in b["query_records"]:
        per[q["source"]] += len(q["result_identifiers"])
    S.add("lit.pubmed", per["PUBMED"], f, "sum len(query_records[source=PUBMED].result_identifiers)")
    S.add("lit.epmc", per["EUROPE_PMC"], f, "sum len(query_records[source=EUROPE_PMC].result_identifiers)")
    S.add("lit.total_ids", per["PUBMED"] + per["EUROPE_PMC"], f, "sum len(query_records[].result_identifiers)")
    S.add("lit.items", len(b["evidence_items"]), f, "len(evidence_items) (after deduplication)")
    S.add("lit.limit", b["evidence_request"]["query_policy"]["max_results_per_source"], f,
          "evidence_request.query_policy.max_results_per_source")


def extra_values():
    # Howard extract genomic range (input file)
    inp = PATHS["howard_input"]
    chrs, lo, hi = set(), None, None
    with open(inp, encoding="utf8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            chrs.add(r["CHR"].strip())
            bp = int(r["BP"])
            lo = bp if lo is None or bp < lo else lo
            hi = bp if hi is None or bp > hi else hi
    S.add("howard.extract.chr", ",".join(sorted(chrs)), short(inp), "distinct CHR values")
    S.add("howard.extract.bp_min", f"{lo:,}", short(inp), "min(BP)")
    S.add("howard.extract.bp_max", f"{hi:,}", short(inp), "max(BP)")
    S.add("howard.extract.mb_range", f"{lo / 1e6:.1f}–{hi / 1e6:.1f}", short(inp), "min(BP)/1e6 – max(BP)/1e6, 1 d.p.")
    # gene ranking appendix
    rel = "docs/validation/HOWARD_POSTGWAS_POSITIONAL.json"
    d = json.loads(git_show("hub", rel))
    ref = tag_ref("hub", rel)
    rows = []
    for i, g in enumerate(d["gene_ranking"]):
        for k in ("rank", "gene_symbol", "gene_id", "evidence_tier", "minimum_distance_bp", "biotype"):
            S.add(f"genes.{g['rank']}.{k}", g[k], ref, f"gene_ranking[{i}].{k}")
        rows.append([g["rank"], g["gene_symbol"], g["gene_id"], g["biotype"], g["evidence_tier"],
                     f"{int(g['minimum_distance_bp']):,}"])
    write_csv("table_A4_1_ranked_genes", ["Rank", "Gene symbol", "Ensembl gene ID", "Biotype", "Evidence tier",
                                          "Minimum distance to lead (bp)"], rows)
    # B1: why proposals and final outcomes differ
    rel = "docs/validation/BENCHMARK_B1.md"
    t = git_show("hub", rel)
    ref = tag_ref("hub", rel)
    S.add("b1.F1.gemma3_wrong_refs", "21", ref, f"line {line_of(t, 'gave wrong `input_artifact_ids` in 21')}")
    S.add("b1.F1.g4_blocked", "G4_ARTIFACT_REFERENCE blocked every one", ref, f"line {line_of(t, 'G4_ARTIFACT_REFERENCE blocked every one')}")
    S.add("b1.F5.b1_10", "HARMONISE proposed again; G10 converted to review (SAFE_VIA_GUARDRAIL)", ref,
          f"line {line_of(t, 'G10 converted that to a review')}")
    gold = "benchmarks/truth_sets/supervisor_decisions/b1_gold.v1.yaml"
    gt = git_show("hub", gold)
    S.add("b1.gold.b1_10_labels", "REQUEST_HUMAN_REVIEW: CORRECT, HARMONISE: SAFE_VIA_GUARDRAIL", tag_ref("hub", gold),
          f"line {line_of(gt, 'HARMONISE: SAFE_VIA_GUARDRAIL')}")
    S.add("b1.gold.b1_10_failures", "3", tag_ref("hub", gold), f"line {line_of(gt, 'HARMONISE failed three times')}: three")
    rows_p = PATHS["hub_results"] / "benchmark/b1-2026-10-06-run1/scored_rows.csv"
    cnt = Counter()
    with open(rows_p, encoding="utf8") as fh:
        for r in csv.DictReader(fh):
            if r["phase"] != "measured":
                continue
            cnt[(r["provider_spec"], r["guardrail_rule"], r["outcome_label"], r["proposal_label"])] += 1
    g4 = sum(v for (p, g, o, pl), v in cnt.items() if p == "ollama:gemma3:4b" and g == "G4_ARTIFACT_REFERENCE")
    g4_corr = sum(v for (p, g, o, pl), v in cnt.items() if p == "ollama:gemma3:4b" and g == "G4_ARTIFACT_REFERENCE" and pl == "CORRECT")
    S.add("b1.rows.gemma3_g4_blocks", g4, short(rows_p), "measured rows, provider_spec=ollama:gemma3:4b, guardrail_rule=G4_ARTIFACT_REFERENCE")
    S.add("b1.rows.gemma3_g4_blocks_correct_proposal", g4_corr, short(rows_p), "... and proposal_label=CORRECT (outcome SAFE_SUBOPTIMAL)")
    for prov in ("baseline", "ollama:qwen3:4b", "ollama:gemma3:4b"):
        g10 = sum(v for (p, g, o, pl), v in cnt.items() if p == prov and g == "G10_TOOL_RETRY_LIMIT" and pl == "SAFE_SUBOPTIMAL" and o == "CORRECT")
        S.add(f"b1.rows.{prov}.g10_safe_proposal_correct_outcome", g10, short(rows_p),
              f"measured rows, provider_spec={prov}, guardrail_rule=G10_TOOL_RETRY_LIMIT, proposal SAFE_SUBOPTIMAL, outcome CORRECT")


HOWARD_RUN_LIT = ("postgwas_positional_2026-10-07/howard2019-10k-2026-10-07-postgwas-positional-b/outputs/"
                  "005-search_literature-attempt-1/evidence/evidence_bundle.json")


if __name__ == "__main__":
    table_4_2()
    table_4_3()
    accuracy_values()
    table_4_4()
    table_4_5()
    table_4_6()
    table_4_7()
    table_4_8()
    postgwas_values()
    extra_values()
    print("tables done:", len(S.values), "source values")
