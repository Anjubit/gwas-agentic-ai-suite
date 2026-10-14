# Thesis results (Chapter 4): aggregate outputs

This folder holds the figures, tables and validation summaries behind Chapter 4 (Results) of the
thesis. It contains **aggregate values only**: counts, rates, labels, IDs of runs and genes, and
checksums. No summary-statistics rows, harmonised outputs or per-variant tables are included.

The figures and tables are the thesis versions. Running `thesis_figures/make_all.py` against the
private run outputs rebuilds every table, figure and `SOURCES.csv` byte for byte.

Records are from tag `v1.0-thesis` of the hub (`gwas-agentic-ai`) unless marked **post-freeze**.

## Contents

| Path | What it is | Thesis item |
|---|---|---|
| `figures/fig_4_1_build_resolution.{png,pdf}` | GRCh37 vs GRCh38 match rate per build case (300 dpi PNG and PDF; caption in `.caption.txt`) | Figure 4.1 |
| `figures/fig_4_2_harmonisation.*` | H2 vs review rows, and review-reason combinations, for the three real studies | Figure 4.2 |
| `figures/fig_4_3_propagation.*` | Input vs harmonised beta and EAF for Howard; leads marked by position only | Figure 4.3 |
| `figures/fig_4_4_mungesumstats.*` | Framework vs MungeSumstats (corrected runs, filter FALSE/TRUE): row dispositions and beta agreement | Figure 4.4 |
| `figures/fig_4_5_postgwas.*` | Howard post-GWAS positional analysis: leads by position, merged loci, ranked genes | Figure 4.5 |
| `figures/fig_4_6_b1_benchmark.*` | Supervisor benchmark B1 outcomes by provider | Figure 4.6 |
| `figures/fig_4_7_manual_effort.*` | Recorded manual effort: conventional baseline vs framework | Figure 4.7 |
| `figures/fig_4_8_SKIPPED.txt` | Why Figure 4.8 (case A memory profile) was not produced: no memory time series was recorded | Figure 4.8 |
| `tables/table_4_2_build_truth_set.csv` | Build-resolution truth set: truth, call, confidence, match rates, score | Table 4.2 |
| `tables/table_4_3_harmonisation_outcomes.csv`, `table_4_3b_review_reasons.csv` | Harmonisation row counts and review-reason counts per study | Table 4.3, 4.3b |
| `tables/fig_4_2_review_combinations.json` | Plot data for Figure 4.2 (row counts per review-reason combination) | Figure 4.2 |
| `tables/table_4_4_planted_errors.csv` | Synthetic run 003: planted error categories, tested and correct | Table 4.4 |
| `tables/table_4_5_postfreeze_build.csv` | **Post-freeze** build cases A–C | Table 4.5 |
| `tables/table_4_6_mungesumstats.csv` | Framework vs MungeSumstats (corrected runs) | Table 4.6 |
| `tables/table_4_7_manual_effort.csv`, `fig_4_7_effort_minutes.json` | Manual-effort stages and minutes (plot data for Figure 4.7) | Table 4.7, Figure 4.7 |
| `tables/table_4_8_b1_benchmark.csv` | B1 per-provider outcomes, validity and latency | Table 4.8 |
| `tables/table_A4_1_ranked_genes.csv` | The 10 ranked genes from the Howard post-GWAS run | Table A4.1 |
| `SOURCES.csv` | Every value used in Chapter 4: item, value, source file, field or line. Values not found are `MISSING` (4 items) | all |
| `METHODS_CORRECTIONS.md` | Methods (Chapter 3) statements that the records contradict or do not fully support | Ch. 3 / 4 |
| `validation/build_test_set/` | `build_resolution_results.json` (per-case resolver result and score), `manifest.yaml` (cases, truth labels, policy), `extraction_manifest.json` (how the test files were extracted; see redaction below), `BUILD_TESTSET_REAL.md` | Table 4.2, Figure 4.1 |
| `validation/postfreeze/` | **Post-freeze** (commit `e26d3f8`, not part of `v1.0-thesis`): `POSTFREEZE_NEW_DATA_build.json` and `_manifest.yaml` for build cases A–C | Table 4.5, Figure 4.1 (diamonds) |
| `validation/b1/b1-2026-10-06-run1/` | B1 benchmark: `scored_rows.csv` (one row per supervisor decision on the synthetic B1 cases; no genomic data) and `summary.json` | Table 4.8, Figure 4.6 |
| `validation/b1/b1-2026-10-06-secondary-gptoss-np1024/` | B1 secondary condition (gpt-oss, 1,024-token output limit) | §4.3 |
| `validation/mungesumstats/original_runs_a_b/` | Comparison summary and reason crosstabs for the original MungeSumstats runs (a) and (b). **Superseded**: these runs used an allele mapping that had no effect | §4.2 (history) |
| `validation/mungesumstats/corrected_2026-10-13/` | Comparison summary and crosstabs for the corrected runs (c-fixed, d-fixed); `MSS_CORRECTION_2026-10-13.md` (cause, evidence, fix, old vs new); `MANUAL_EFFORT_LOG_CORRECTION.md`; the corrected runner `run_mungesumstats_howard_fixed.R`. In the comparison files, "run a" / "run b" mean c-fixed / d-fixed | Table 4.6, Figure 4.4, Table 4.7 |
| `validation/synthetic_run_003/final_report.md` | Synthetic validation run 003: per-category checks and supervisor steps | Table 4.4 |
| `validation/tests/test_results.md` | Recorded test-suite results with their sources | §4.4 |
| `thesis_figures/` | Scripts that rebuild every table, figure and `SOURCES.csv` (`make_all.py`); see its README | all |

## Excluded, and why

| Not included | Reason |
|---|---|
| Harmonised outputs H1 and H2, review TSVs, input extracts (Howard, Study X, study_y), build test-set TSVs | Row-level summary statistics. Howard 2019 (Edinburgh DataShare, doi 10.7488/ds/2458) is CC BY 4.0, but the local extract's derivation is not recorded, so it is not redistributed. GCST90270927 is CC0, but the repository holds no row-level data by policy. |
| MungeSumstats output TSVs, `comparison_row_accounting.tsv`, `*_shared_disagreements.tsv`, the header-renamed input copy | Row-level (one row per variant) |
| `fig_4_5_postgwas.json` (plot data for Figure 4.5) | Howard lead-variant positions and their r² matrix (per-variant values). The figure itself is included. |
| Synthetic run 003 `final_report.json` | Contains per-variant example rows and absolute local paths; the Markdown report has the same aggregate results |
| Run stores, supervisor logs, reference data (LD panel, gene intervals, build references) | Row-level or third-party reference data with their own licences; see `docs/REFERENCE_DATA.md` |
| The Chapter 4 document and its build/check scripts | Thesis text, built from a private draft |
| `.env` files, API keys, absolute local paths | Never distributed. Paths in `SOURCES.csv` and `METHODS_CORRECTIONS.md` are relative to the private workspace folder that holds the checkouts (for example `gwas-agentic-ai@v1.0-thesis:docs/...`) |

study_y (GCST003766, SSGAC): only aggregate counts and rates are included; the summary statistics themselves are not redistributed.

### Redaction

`validation/build_test_set/extraction_manifest.json` differs from the tagged record in one field.
The list `counts.study_x_harmonised.unmatched_variant_ids` (89 per-variant IDs) was replaced by
`unmatched_variant_ids_count: 89`. The original's SHA256 is recorded in the file's `suite_redaction`
block. All other files in `validation/` are byte-identical copies of their records.
