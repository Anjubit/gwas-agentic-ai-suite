# Scripts

Every runnable script in the suite, with what it does, what it reads and what it writes.
The same text is in a comment header at the top of each file. Run Python scripts with
their own tool's environment (for example `hub/.venv/bin/python`) after `source setup_env.sh`.
Outputs under `results/` are ignored by Git.

## Hub: running the pipeline

| Script | What it does | Inputs | Outputs |
|---|---|---|---|
| [`hub/scripts/run_agent.py`](../hub/scripts/run_agent.py) | Run one governed Supervisor session (baseline or Ollama provider) with the real tools. | run_config YAML; --provider, --run-id, --results, optional --model/--policy/--postgwas-config; GWAS_* tool and reference variables | run directory under --results (supervisor/final_report.html/.json, run_manifest.json, decisions.jsonl); JSON summary on stdout |
| [`hub/scripts/run_pipeline.py`](../hub/scripts/run_pipeline.py) | Run one governed build → harmonise pass without the Supervisor. | run_config YAML; optional --run-id and --results; GWAS_BUILD_AGENT_ROOT, GWAS_HARMONISER_*, GWAS_HARMONISATION_REFERENCE_ROOT | run directory &lt;results&gt;/&lt;run_id&gt;/ with build resolution, H1/H2 and manifest |
| [`hub/scripts/report_pipeline.py`](../hub/scripts/report_pipeline.py) | Render the full pipeline HTML report for a finished run (read-only on the run). | run directory; --html path; optional --json, --ld-recheck JSON, --generated-at | HTML report (and optional JSON) at the given paths |

## Hub: validation

| Script | What it does | Inputs | Outputs |
|---|---|---|---|
| [`hub/scripts/validation/extract_build_real_testset.py`](../hub/scripts/validation/extract_build_real_testset.py) | Stream the GWAS Catalog files (GCST90270927, GCST003766) into the 10,000-row chromosome-1 test extracts. | --output-dir, optional --limit; network access to the GWAS Catalog FTP | extract TSVs and extraction manifest in --output-dir |
| [`hub/scripts/validation/run_build_real_testset.py`](../hub/scripts/validation/run_build_real_testset.py) | Run the build resolver on the real-data build truth set and score the calls. | --manifest, --reference-registry, --reference-root, --resolver-root, --results, --markdown | per-case results under --results and a Markdown summary at --markdown |
| [`hub/scripts/validation/validate_postgwas_positional.py`](../hub/scripts/validation/validate_postgwas_positional.py) | Check a finished POSITIONAL_ONLY post-GWAS run from its written artifacts (read-only). | run directory, --json, --markdown, optional --sensitivity-kb and --sensitivity-output | validation JSON and Markdown at the given paths |
| [`hub/scripts/synthetic_validation/select_reference_sites.py`](../hub/scripts/synthetic_validation/select_reference_sites.py) | Select real GRCh37 reference sites for the synthetic validation data (harmoniser environment). | --grch37-table, --grch38-table, --fasta, --dbsnp, --out | selected-site table at --out |
| [`hub/scripts/synthetic_validation/run_synthetic_validation.py`](../hub/scripts/synthetic_validation/run_synthetic_validation.py) | Synthetic end-to-end validation: prepare planted data, run the real tools with the baseline Supervisor, evaluate. | stage (prepare | run | evaluate); optional --out, --run-id, --no-exclusion-cases; GWAS_* variables | run directory (default results/synthetic_validation/) with truth set, run outputs, evaluation report and SHA256SUMS |

## Hub: B1 Supervisor benchmark

| Script | What it does | Inputs | Outputs |
|---|---|---|---|
| [`hub/scripts/benchmark/run_b1.py`](../hub/scripts/benchmark/run_b1.py) | Run the B1 Supervisor decision benchmark over the frozen checkpoints. | --provider (repeatable), --repeats, optional --cloud-approval/--out/--num-predict/--condition; APPROVED gold labels | run directory under results/benchmark/ (rows.jsonl, manifest.json, per-call decision logs) |
| [`hub/scripts/benchmark/harness.py`](../hub/scripts/benchmark/harness.py) | B1 benchmark helper module: rebuild a frozen checkpoint and record one Supervisor decision. | imported by run_b1.py (gold labels, provider) | per-call records returned to run_b1.py |
| [`hub/scripts/benchmark/score_b1.py`](../hub/scripts/benchmark/score_b1.py) | Score a recorded B1 run offline (no model is called). | a results/benchmark/&lt;run&gt; directory | summary.json and scored rows in that directory |
| [`hub/scripts/benchmark/scoring.py`](../hub/scripts/benchmark/scoring.py) | B1 scoring helper module (implements the gold file's scoring rules). | recorded rows (imported by score_b1.py) | scores returned to the caller |
| [`hub/scripts/benchmark/tables_b1.py`](../hub/scripts/benchmark/tables_b1.py) | Print the Markdown tables of BENCHMARK_B1.md from scored summaries. | one or more summary.json files | Markdown tables on stdout |
| [`hub/scripts/benchmark/plots_b1.py`](../hub/scripts/benchmark/plots_b1.py) | Draw the B1 benchmark figures as deterministic SVG. | output directory, one or more summary.json files | SVG files in the output directory |
| [`hub/scripts/benchmark/html_b1.py`](../hub/scripts/benchmark/html_b1.py) | Build the self-contained HTML view of the B1 benchmark. | output HTML path, primary and secondary summary.json, figures directory, BENCHMARK_B1.md | one HTML file |

## Hub: reference data

| Script | What it does | Inputs | Outputs |
|---|---|---|---|
| [`hub/scripts/reference_data/build_gene_reference.py`](../hub/scripts/reference_data/build_gene_reference.py) | Build the post-GWAS gene-interval table from an Ensembl GTF. | GTF.gz path, output TSV path | gene-interval TSV and &lt;out&gt;.report.json beside it |

## MungeSumstats baseline (same files in hub/scripts/baselines/)

| Script | What it does | Inputs | Outputs |
|---|---|---|---|
| [`baselines/mungesumstats/scripts/baselines/run_mungesumstats_howard.R`](../baselines/mungesumstats/scripts/baselines/run_mungesumstats_howard.R) | Run MungeSumstats runs (a) and (b) on the Howard extract with every parameter explicit. | GWAS_BUILD_HOWARD_INPUT; the isolated R library (R_LIBS_USER) | results/baselines/ (MSS output TSVs, per-run log folders, step2_driver.log) |
| [`baselines/mungesumstats/scripts/baselines/run_mungesumstats_howard_c.R`](../baselines/mungesumstats/scripts/baselines/run_mungesumstats_howard_c.R) | Diagnostic MungeSumstats run (c): as run (a) but with infer_eff_direction = FALSE. | GWAS_BUILD_HOWARD_INPUT; the isolated R library (R_LIBS_USER) | results/baselines/howard_mss_diagnostic_c.tsv and its log folder |
| [`baselines/mungesumstats/scripts/baselines/compare_mungesumstats_howard.py`](../baselines/mungesumstats/scripts/baselines/compare_mungesumstats_howard.py) | Compare the MungeSumstats Howard outputs with the harmoniser H2 (descriptive). | --input (or GWAS_BUILD_HOWARD_INPUT), --ours-dir (or GWAS_MSS_OURS_DIR), --baseline-dir; checks input and H2 SHA256 | comparison_summary.json, row accounting and per-run cross-tab/disagreement TSVs in --baseline-dir |

## Harmoniser

| Script | What it does | Inputs | Outputs |
|---|---|---|---|
| [`harmoniser/scripts/run_canonical_grch37.py`](../harmoniser/scripts/run_canonical_grch37.py) | The canonical GRCh37 harmoniser: map columns, check against GRCh37 with GWASLab, QC, derive GRCh38 positions. | --input, --mapping, --study-config, --qc-profile, --reference-bundle, --legacy-root, --outdir, --output-prefix and options | &lt;prefix&gt;.harmonized.tsv.gz (H1), .filtered.tsv.gz, .review.*.tsv.gz, .qc_metrics.json, .qc_steps.tsv, .metadata.yaml in --outdir |
| [`harmoniser/scripts/harmonize_gwas.py`](../harmoniser/scripts/harmonize_gwas.py) | Safe wrapper: build-resolution and readiness checks, then run_canonical_grch37.py with a run contract. | --input, --mapping, --study-config, --qc-profile, --reference-bundle, --outdir, --output-prefix, optional --legacy-root | status.json, run_manifest.json and wrapper.log in --outdir, plus the runner's outputs; JSON summary on stdout |
| [`harmoniser/scripts/preflight_harmonization.py`](../harmoniser/scripts/preflight_harmonization.py) | Pre-flight check: build resolution for the runner plus reference-bundle readiness. | --input, --study-config, --reference-bundle, --output-dir, optional --controlled-validation-assume-grch37, --json-out | readiness report on stdout and optionally at --json-out |
| [`harmoniser/scripts/readiness_check.py`](../harmoniser/scripts/readiness_check.py) | Fail-fast environment and reference-bundle readiness checks. | --reference-bundle, --output-dir | PASS/FAIL lines on stdout; non-zero exit on failure |
| [`harmoniser/scripts/readiness_check_profiled.py`](../harmoniser/scripts/readiness_check_profiled.py) | Reference-bundle readiness check for one named profile. | --reference-bundle, --output-dir, optional --profile and --json-out | readiness report on stdout and optionally at --json-out |
| [`harmoniser/scripts/generate_report_stats_plots.py`](../harmoniser/scripts/generate_report_stats_plots.py) | Compute report statistics and draw QC plots from a harmonised (filtered) output. | --filtered-tsv, --metadata-yaml, optional --outdir and --output-prefix | &lt;prefix&gt;.report_stats.json and Q-Q, Manhattan, beta, EAF and p-value plots |
| [`harmoniser/scripts/assemble_html_report.py`](../harmoniser/scripts/assemble_html_report.py) | Assemble the static HTML harmonisation report from existing artifacts. | --report-stats-json, --metadata-yaml, optional --outdir and --output-prefix | &lt;prefix&gt;.report.html |
| [`harmoniser/scripts/run_harmonization_job.py`](../harmoniser/scripts/run_harmonization_job.py) | Run harmonize_gwas.py from a JSON job specification (used by the PBS template). | JOB_SPEC.json | whatever harmonize_gwas.py writes; its exit code |
| [`harmoniser/scripts/submit_harmonization_pbs.py`](../harmoniser/scripts/submit_harmonization_pbs.py) | Write a job specification and submit a harmonisation job to PBS with qsub. | the harmonize_gwas.py path arguments; optional --ncpus, --memory, --walltime, --queue, --project | job_spec.json, pbs_job_id.txt and PBS log paths in the run directory; JSON summary on stdout |
| [`harmoniser/scripts/pull_hpc_results.sh`](../harmoniser/scripts/pull_hpc_results.sh) | Copy the small report-oriented files of a finished HPC run to this machine (large TSVs stay remote). | USER@HPC, remote run directory, local run directory | status, manifests, QC, report, plot and log files in the local directory |

## Build resolver

| Script | What it does | Inputs | Outputs |
|---|---|---|---|
| [`build-resolver/hpc_build_runner.py`](../build-resolver/hpc_build_runner.py) | Copy the first rows of a summary-statistics file from an HPC host over SSH and run the build agent locally. | remote file path, --name, optional --rows/--sample-size; GWAS_HPC_HOST, GWAS_BUILD_AGENT_EXECUTABLE, GWAS_BUILD_REFERENCE_ROOT | ~/gwas-build-agent-data/results/&lt;name&gt;/ (build JSON and HTML report) |

## Setup

| Script | What it does |
|---|---|
| [`setup_env.sh`](../setup_env.sh) | Sets all `GWAS_*` variables relative to the repository root, reads `.env`, and writes the harmoniser's local reference bundle from its template. Use `source setup_env.sh`. |

## Command-line tools installed with each package

| Command | Package | Entry point |
|---|---|---|
| `gwas-build-agent` | `build-resolver/` | `gwas_build_agent.cli:main` |
| `gwas-postgwas` | `postgwas/` | `gwas_postgwas.cli:main` |
| `litagent` | `literature/` | `litagent.cli:app` |

Run `<command> --help` inside that package's environment for its options.
