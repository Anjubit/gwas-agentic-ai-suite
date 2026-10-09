# VALIDATION.md

Use this file name for the per-skill validation record: `VALIDATION.md`.

## Validation Hold

- Hold date: 2026-05-12
- Decision owner: santiagod
- Recorded by: Codex
- Validation stage at hold: T2 Internal Validation
- Hold status: active
- Decision: Pause further GWAS Harmonization validation activity while development shifts to a new skill for converting existing skills into PBS-ready HPC pipelines.
- Reason: Remaining full-scale validation is better suited to the PBS-based HPC system because the laptop is resource-constrained for large reference assets, large GWAS inputs, long-running runs, and repeated validation cycles.
- Evidence preserved: Existing validation rounds remain the current evidence base for the local implementation boundary.
- Work not to claim during hold:
  - no new validation-tier promotion
  - no claim that the current dbSNP-enabled path has been fully validated on the complete realistic file
  - no cross-environment or external T3 validation claim
- Resume condition: Resume GWAS Harmonization validation after the HPC pipeline-conversion path and secure MCP/PBS bridge are designed, reviewed, and tested on a controlled harmonization case.
- Compatibility notes: This is a validation-governance decision only. It does not change harmonization behavior, QC policy, emitted artifacts, or reporting semantics.

## Validation Round

- Validation date: 2026-04-30
- Validator: Codex
- Validation stage: T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the current local reference bundle, the current harmonization runner, the current report-statistics helper, and the current HTML report assembler
- Test scenario: Add exact version capture to emitted provenance artifacts without changing harmonization behavior, then validate that the new metadata, `report_stats.json`, and final HTML report record versions correctly on a fresh realistic `50k` subset run
- Expected behavior: The harmonization metadata YAML should emit exact Python and package versions for the active harmonization path, `report_stats.json` should carry its own runtime versions plus the upstream harmonization runtime block, and the final HTML report should render those captured versions without changing the underlying scientific outputs
- Observed behavior: The fresh `50k` subset run completed successfully, the new `runtime_environment` block appeared in metadata YAML, `report_stats.json` captured both report-helper and upstream harmonization versions, and the final HTML report rendered a `Version Provenance` table with exact version strings from the active local environment
- Issues found:
  - No scientific or filtering behavior changed
  - No active CLI versions were captured because no external CLI tool is part of the validated local run path for this workflow slice
  - The same non-fatal dbSNP parser warning and local Arrow/sysctl warnings still appeared during validation
- Actions taken:
  - Updated `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py` to emit `runtime_environment` in metadata YAML
  - Updated `.agents/skills/gwas-harmonization/scripts/generate_report_stats_plots.py` to emit a `runtime_environment` block for report statistics plus the upstream harmonization runtime block
  - Updated `.agents/skills/gwas-harmonization/scripts/assemble_html_report.py` to render exact version provenance from emitted artifacts and the active HTML assembly environment
  - Validated on a fresh realistic subset output root rather than changing the harmonization design or moving to a full-scale run
- Outcome: pass_with_caveats
- Follow-up needed: The next useful step is still full realistic-file validation of the current dbSNP-enabled path, not more provenance redesign.

### Validation run inputs and output root

- Input file: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.subset50k.txt.gz`
- Runner: `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py`
- Mapping: `<COLLABORATOR_LEGACY_ROOT>/scripts/configs/validation/local_glaucoma_mtag_mapping.yaml`
- Study config: `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml`
- Reference bundle: `.agents/skills/gwas-harmonization/references/reference-bundle.local.yaml`
- Report-statistics helper: `.agents/skills/gwas-harmonization/scripts/generate_report_stats_plots.py`
- HTML report assembler: `.agents/skills/gwas-harmonization/scripts/assemble_html_report.py`
- Fresh output root: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-version-provenance`

### Versions now captured

- Harmonization metadata YAML:
  - Python version
  - Python executable path
  - `gwaslab`
  - `pandas`
  - `PyYAML`
  - `pysam`
  - `pyfaidx`
- Report-statistics JSON:
  - report-helper Python version
  - report-helper Python executable path
  - `numpy`
  - `pandas`
  - `scipy`
  - `matplotlib`
  - `PyYAML`
  - upstream harmonization runtime block copied from metadata YAML
- Final HTML report:
  - rendered version provenance table for harmonization
  - rendered version provenance table for report statistics
  - rendered version provenance table for HTML assembly

### Exact versions observed during validation

- Python: `3.12.4`
- `gwaslab`: `4.1.6`
- `pandas`: `2.3.3`
- `PyYAML`: `6.0.3`
- `pysam`: `0.22.1`
- `pyfaidx`: `0.9.0.4`
- `numpy`: `1.26.4`
- `scipy`: `1.17.1`
- `matplotlib`: `3.8.4`

### What was not captured

- Active CLI tool versions were not captured because no external CLI tool is active in the validated local run path for this workflow slice
- Optional tools such as `CrossMap`, `bcftools`, `bgzip`, and `tabix` were not added to the captured-version block because they were not part of this actual validated execution boundary

### Validation check result

- Metadata YAML contains `runtime_environment` with exact version strings
- `report_stats.json` contains:
  - `runtime_environment.report_stats_helper`
  - `runtime_environment.upstream_harmonization`
- Final HTML report contains a `Version Provenance` table rendering exact captured versions
- The run otherwise behaved consistently with prior validated subset runs:
  - `50,000` canonical harmonized
  - `49,996` canonical filtered
  - `50,000` derived harmonized
  - `49,981` derived filtered
  - `15` derived liftover-unmapped

### Caveat notes

- Non-fatal dbSNP parser warning still appeared: `[W::vcf_parse_info] Extreme INFO/RS value encountered and set to missing at NC_000001.10:3566430`
- Non-fatal Arrow/sysctl warnings still appeared during helper execution
- No new packages were installed in this step

## Validation Round

- Validation date: 2026-04-29
- Validator: Codex
- Validation stage: T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the current local reference bundle, the current harmonization runner, the current report-statistics helper, and the current HTML report assembler
- Test scenario: Run the full current local GWAS harmonization plus reporting stack end to end on `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.pval_lt_0.05.txt.gz` without redesigning the workflow and confirm that the final HTML report is sourced from this run's real artifacts
- Expected behavior: The current local-first workflow should complete harmonization, dbSNP-aware annotation/policy, derived `GRCh38`, pre-reporting review outputs, report statistics/static plots, and final HTML report assembly in a fresh output root; the report should reflect this exact run rather than reusing the earlier subset report scope text
- Observed behavior: The full stack completed successfully on `679,932` input rows, emitted a complete artifact set under `gwas-harmonization-runs/glaucoma-pval-lt-0-05-e2e/`, and the refreshed HTML report now states its run scope dynamically from the current input/artifact root rather than the older 50k subset run
- Issues found:
  - The first assembled HTML report inherited one stale hard-coded subset-scope note from the earlier `glaucoma-subset50k-prereporting-v1` presentation layer; this was a real report-layer provenance mismatch and was corrected before close-out
  - Source build still remains undeclared in the input materials, so the run still records an explicit `GRCh37` assumption for reference checking
  - The GRCh37 dbSNP VCF still emits the same non-fatal parser warning and the local environment still emits non-fatal Arrow/sysctl warnings
  - The Manhattan SVG artifact is very large relative to the PNG companion
- Actions taken:
  - Reused the validated glaucoma MTAG mapping and runtime-safe study config pattern already used in prior local runs
  - Ran `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py` in a fresh output root with the provided `pval_lt_0.05` input
  - Ran `.agents/skills/gwas-harmonization/scripts/generate_report_stats_plots.py` against the emitted canonical filtered artifact
  - Updated `.agents/skills/gwas-harmonization/scripts/assemble_html_report.py` so the scope note is derived from the current run input path and reporting row count
  - Reassembled the final HTML report and re-checked report values directly against the filtered TSV, metadata YAML, and `report_stats.json`
- Outcome: pass_with_caveats
- Follow-up needed: The next useful step is optional metadata-version capture or optional SVG-size refinement, not another local redesign of the harmonization/reporting stack.

### Exact inputs and output root

- Input file: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.pval_lt_0.05.txt.gz`
- Input data rows: `679,932`
- Runner: `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py`
- Mapping: `<COLLABORATOR_LEGACY_ROOT>/scripts/configs/validation/local_glaucoma_mtag_mapping.yaml`
- Study config: `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml`
- Reference bundle: `.agents/skills/gwas-harmonization/references/reference-bundle.local.yaml`
- Report-statistics helper: `.agents/skills/gwas-harmonization/scripts/generate_report_stats_plots.py`
- HTML report assembler: `.agents/skills/gwas-harmonization/scripts/assemble_html_report.py`
- Fresh output root: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-pval-lt-0-05-e2e`

### Harmonization result summary

- Canonical `GRCh37` harmonized rows: `679,932`
- Canonical `GRCh37` filtered rows: `679,877`
- Derived `GRCh38` harmonized rows: `679,932`
- Derived `GRCh38` filtered rows: `679,699`
- Derived liftover-unmapped rows: `179`

### dbSNP summary

- `confirmed = 679,877`
- `backfilled = 0`
- `mismatch = 11`
- `no_match = 44`
- `dbsnp_review_count = 55`

### Review-bucket summary

- `strand_ambiguous = 102,819`
- `derived_liftover_unmapped = 179`
- `dbsnp_mismatch = 11`
- `dbsnp_no_match = 44`
- `duplicate_variant = 0`
- `multiallelic_style = 0`
- QC passed rows: `679,877`
- QC excluded rows: `55`
- QC flagged rows: `102,806`

### Runtime summary

- Harmonization metadata runtime: `1087.071` seconds
- Harmonization wall-clock via `/usr/bin/time -p`: `4944.61` seconds
- Harmonization stage timings:
  - `input_read_mapping_seconds = 4.01`
  - `tabular_normalization_seconds = 15.948`
  - `canonical_grch37_reference_seconds = 23.817`
  - `dbsnp_annotation_seconds = 815.815`
  - `derived_grch38_liftover_seconds = 9.904`
  - `output_writing_seconds = 53.715`
- Report-statistics/plots wall-clock: `21.56` seconds
- HTML assembly wall-clock after the scope-note fix: `7.35` seconds

### Report-statistics and plot artifacts produced

- `glaucoma-pval-lt-0-05-e2e-canonical-grch37.report_stats.json`
- `glaucoma-pval-lt-0-05-e2e-canonical-grch37.plot.qq.png`
- `glaucoma-pval-lt-0-05-e2e-canonical-grch37.plot.manhattan.png`
- `glaucoma-pval-lt-0-05-e2e-canonical-grch37.plot.manhattan.svg`
- `glaucoma-pval-lt-0-05-e2e-canonical-grch37.plot.effect_beta_distribution.png`
- `glaucoma-pval-lt-0-05-e2e-canonical-grch37.plot.effect_allele_frequency_distribution.png`
- `glaucoma-pval-lt-0-05-e2e-canonical-grch37.plot.pvalue_distribution.png`

### Report-statistics summary result

- `reporting_row_count = 679,877`
- `lambda_gc = 12.987848503958297`
- `lambda_gc_from_zscore = 12.987848503913039`
- `min_p = 1.67554025554e-149`
- `count_lt_5e8 = 20,800`
- `count_lt_1e5 = 43,853`

### Final HTML report output

- Final HTML report: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-pval-lt-0-05-e2e/glaucoma-pval-lt-0-05-e2e-canonical-grch37.report.html`
- HTML report size after the scope-note fix: `30,440` bytes

### Provenance confirmation

- The report is built from this run's artifact root: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-pval-lt-0-05-e2e`
- The refreshed HTML report now states the current input path directly and no longer claims it is the earlier validated 50k subset report
- Verified matching values across filtered TSV, metadata YAML, and `report_stats.json`:
  - `rows_filtered_tsv = 679,877`
  - `rows_report_stats = 679,877`
  - `rows_metadata = 679,877`
  - `min_p = 1.67554025554e-149`
  - `count_lt_5e8 = 20,800`
  - `count_lt_1e5 = 43,853`
  - `dbsnp_confirmed = 679,877`
  - `dbsnp_backfilled = 0`
  - `dbsnp_mismatch = 11`
  - `dbsnp_no_match = 44`
  - `derived_unmapped = 179`

### Package and caveat notes

- Packages installed in this step: none
- Non-fatal warning during dbSNP annotation: `[W::vcf_parse_info] Extreme INFO/RS value encountered and set to missing at NC_000001.10:879674`
- Non-fatal local environment warnings: Arrow/sysctl CPU-probing warnings during helper execution
- Additional caveat: the Manhattan SVG companion is very large (`74,716,159` bytes), so the PNG remains the practical default figure for most uses

## Validation Round

- Validation date: 2026-04-29
- Validator: Codex
- Validation stage: T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the existing `glaucoma-subset50k-prereporting-v1` artifact root, and the current HTML report/statistics helpers
- Test scenario: Re-verify the HTML report provenance against the validated 50k subset artifacts and improve scientific presentation without changing underlying harmonization results
- Expected behavior: The report should still resolve to the validated 50k subset artifact root, its key counts and summary values should match the filtered TSV plus metadata/report-stats artifacts, and the presentation layer should improve figure readability and table containment without altering the report data source
- Observed behavior: The provenance check passed with no mismatch, and the refreshed report now uses a larger dedicated Manhattan section, click-to-expand figure viewing, scroll-safe wide tables, and a clearer explicit subset-scope note
- Issues found:
  - No data-sourcing mismatch was found
  - The report still does not display exact tool version strings because those are not yet recorded in emitted harmonization metadata
  - The refreshed Manhattan SVG is useful for browser zooming but is materially larger than the PNG artifact
- Actions taken:
  - Re-checked the HTML summary counts directly against the filtered TSV, `report_stats.json`, and metadata YAML
  - Confirmed matching values for `reporting_row_count`, minimum p-value, significance-threshold counts, dbSNP summary counts, and derived unmapped count
  - Regenerated the Manhattan plot from the same canonical filtered subset data at larger size and emitted an SVG companion
  - Updated the HTML report assembly layer to give Manhattan its own full-width section, add a lightweight modal/new-tab zoom path for figures, and wrap tables in horizontally scrollable containers
- Outcome: pass_with_caveats
- Follow-up needed: Future refinement can focus on optional metadata version capture or more polished multi-run reporting, not on this single-run subset report’s data provenance.

### Provenance re-check result

- Report artifact root re-confirmed: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1`
- Reporting dataset re-confirmed: canonical `GRCh37` filtered output only
- No sourcing mismatch found between:
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.filtered.tsv.gz`
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.report_stats.json`
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.metadata.yaml`
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.report.html`

### Verified matching values

- `rows_filtered_tsv = 49,996`
- `rows_report_stats = 49,996`
- `rows_metadata = 49,996`
- `lambda_gc = 1.1956701891725874`
- `min_p = 4.40712007876e-51`
- `count_lt_5e8 = 65`
- `count_lt_1e5 = 181`
- `dbsnp_confirmed = 49,996`
- `dbsnp_backfilled = 0`
- `dbsnp_mismatch = 1`
- `dbsnp_no_match = 3`
- `derived_unmapped = 15`

### Presentation changes made

- Added explicit subset-scope note stating that the report is based on the validated 50k subset artifact set and is not a full-file GWAS report
- Moved the Manhattan plot into a dedicated full-width section
- Regenerated the Manhattan PNG at larger size and higher effective resolution
- Added Manhattan SVG output for sharper browser zooming
- Added lightweight click-to-expand modal behavior for figures
- Added direct open-in-new-tab figure links
- Wrapped wide tables, including the top-hit snapshot, in horizontally scrollable containers

### Refreshed figure/report assets

- `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.manhattan.png`
  - refreshed size: `267K`
- `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.manhattan.svg`
  - new size: `5.3M`
- `glaucoma-subset50k-prereporting-v1-canonical-grch37.report.html`
  - refreshed size: `30K`
- `glaucoma-subset50k-prereporting-v1-canonical-grch37.report_stats.json`
  - refreshed size: `8.5K`

### Deferred items

- Exact tool/package version display in the report remains deferred until version strings are emitted in harmonization metadata
- The report remains static and single-run only
- No underlying harmonization values or QC decisions were changed in this step

## Validation Round

- Validation date: 2026-04-29
- Validator: Codex
- Validation stage: T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the validated `glaucoma-subset50k-prereporting-v1` artifact root, and a new skill-local HTML report assembly helper over the existing report-ready artifacts
- Test scenario: Assemble the final static HTML report from the existing validated 50k subset metadata, review-table metadata, report-stats JSON, and static plot PNGs without rerunning harmonization
- Expected behavior: The helper should read the existing report-ready artifacts, render one polished HTML report with embedded static figures and clean summary tables, and preserve methods/provenance details for reproducibility
- Observed behavior: The helper completed successfully and emitted a single styled HTML report file in the existing artifact root without requiring any new packages or any report-input regeneration
- Issues found:
  - Explicit tool versions are still not recorded in the harmonization metadata, so the report can name the tools used but cannot yet display exact version strings from emitted metadata
  - The same non-fatal Arrow CPU-probing warnings appear in this local environment during helper execution, but they do not block HTML assembly
  - The report is static and single-run only; richer cross-run reporting remains intentionally out of scope
- Actions taken:
  - Added `.agents/skills/gwas-harmonization/scripts/assemble_html_report.py`
  - Reused the existing `report_stats.json`, metadata YAML, and static PNG plots generated in the prior reporting-prep step
  - Used existing Python stack only; no templating package was installed
  - Rendered the report with inline CSS and `pandas.to_html()`-based summary tables
- Outcome: pass_with_caveats
- Follow-up needed: The next useful step is optional refinement of metadata version capture or optional multi-run reporting support, not further core harmonization changes.

### HTML report assembly inputs

- Helper: `.agents/skills/gwas-harmonization/scripts/assemble_html_report.py`
- Report-stats JSON: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1/glaucoma-subset50k-prereporting-v1-canonical-grch37.report_stats.json`
- Metadata YAML: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1/glaucoma-subset50k-prereporting-v1-canonical-grch37.metadata.yaml`
- Reused static figures:
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.qq.png`
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.manhattan.png`
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.effect_beta_distribution.png`
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.effect_allele_frequency_distribution.png`
  - `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.pvalue_distribution.png`

### HTML report output

- Final HTML report: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1/glaucoma-subset50k-prereporting-v1-canonical-grch37.report.html`
- HTML report size: `23,521` bytes

### What the HTML report includes

- Report header and run context
  - report title
  - generation timestamp
  - input dataset path
  - phenotype / study context
  - canonical and derived build summary
  - source build declared / inferred / assumed presentation
  - tool names from metadata
- Executive summary
  - reporting row count
  - lambda GC
  - minimum p-value
  - count of `p < 5e-8`
  - count of `p < 1e-5`
  - dbSNP confirmed and backfilled summary cards
  - derived unmapped row count
- Figures
  - QQ plot
  - Manhattan plot
  - effect-size distribution
  - effect allele frequency distribution
  - p-value distribution
- Summary tables
  - row accounting
  - review bucket counts
  - p-value summary
  - effect summary
  - frequency summary
  - top-hit snapshot
- Review and warnings section
  - dbSNP mismatch
  - dbSNP no_match
  - derived liftover unmapped
  - strand-ambiguous rows
  - duplicate rows
  - multiallelic-style rows
  - explicit note that some implemented categories may be unpopulated in the current run
- Methods and semantics section
  - canonical filtered `GRCh37` reporting dataset only
  - `beta`
  - `effect_allele_frequency`
  - `report_chr`
  - chromosome order `1..22`, `X`, `Y`, `MT`
  - exact lambda GC definition
  - p-value clipping rule
  - note that report statistics are not based on derived `GRCh38` output
- Artifact appendix and provenance section
  - paths to key inputs and outputs
  - note that explicit tool versions are not yet recorded in metadata

### Package and implementation notes

- Packages used:
  - `pandas`
  - `PyYAML`
  - Python standard library (`json`, `html`, `datetime`, `pathlib`)
- Packages installed in this step: none
- Templating approach:
  - inline CSS
  - direct HTML assembly in Python
  - `pandas.to_html()` for table rendering

## Validation Round

- Validation date: 2026-04-29
- Validator: Codex
- Validation stage: T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the validated `glaucoma-subset50k-prereporting-v1` artifact root, and a new skill-local report-statistics/plots helper over the canonical filtered artifact set
- Test scenario: Generate the first static report statistics and plot artifacts from the existing validated real-data 50k subset outputs without rerunning the harmonization workflow and without building the final HTML report layer
- Expected behavior: The helper should read the canonical `GRCh37` filtered TSV plus metadata YAML, compute exact summary statistics including `lambda_gc` via `scipy.stats.chi2`, emit static plots, and write a machine-readable summary artifact that records the field semantics and transform definitions used
- Observed behavior: The helper completed successfully after forcing a non-interactive `Agg` backend, and it emitted the expected static plot set plus a report-stats JSON summary from the existing validated subset artifact root
- Issues found:
  - The local agent environment required an explicit non-interactive `matplotlib` backend to avoid an abort-trap failure during the first plotting attempt
  - The helper step still emits the same non-fatal Arrow CPU-probing warnings seen elsewhere in this local environment, but they did not block completion
  - The final HTML/report-rendering layer remains intentionally unimplemented
- Actions taken:
  - Added `.agents/skills/gwas-harmonization/scripts/generate_report_stats_plots.py`
  - Used `pandas`, `numpy`, `scipy`, and `matplotlib` only; no new plotting packages were added
  - Implemented exact `lambda_gc` via `scipy.stats.chi2.isf()` and `scipy.stats.chi2.ppf()` rather than a hard-coded chi-square median approximation
  - Set `MPLCONFIGDIR` to a writable skill-local output directory and forced `MPLBACKEND=Agg`
- Outcome: pass_with_caveats
- Follow-up needed: The next useful step is the final HTML report assembly layer that consumes the existing metadata, review tables, report-stats JSON, and static plot outputs.

### Report-stats helper inputs

- Helper: `.agents/skills/gwas-harmonization/scripts/generate_report_stats_plots.py`
- Canonical filtered TSV: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1/glaucoma-subset50k-prereporting-v1-canonical-grch37.filtered.tsv.gz`
- Metadata YAML: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1/glaucoma-subset50k-prereporting-v1-canonical-grch37.metadata.yaml`
- Existing artifact root reused: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1`

### Plot and statistics artifacts produced

- `glaucoma-subset50k-prereporting-v1-canonical-grch37.report_stats.json`
- `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.qq.png`
- `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.manhattan.png`
- `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.effect_beta_distribution.png`
- `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.effect_allele_frequency_distribution.png`
- `glaucoma-subset50k-prereporting-v1-canonical-grch37.plot.pvalue_distribution.png`

### Statistic definitions exercised by this run

- Reporting dataset: canonical `GRCh37` filtered output only
- Effect field: `beta`
- Frequency field: `effect_allele_frequency`
- Chromosome field: `report_chr`
- Chromosome ordering: `1..22`, `X`, `Y`, `MT`
- P-value transform clipping rule: clip into `[numpy.finfo(float64).tiny, 1.0]` before p-value-based transforms and plots
- QQ expected values: `-log10(i / (n + 1))` for ranks `i = 1..n`
- Lambda GC:
  - primary definition: `lambda_gc = median(chi2.isf(clipped pvalue, df=1)) / chi2.ppf(0.5, df=1)`
  - distribution library: `scipy.stats.chi2`
  - optional cross-check also recorded from `zscore^2`
- Manhattan y-axis: `-log10(clipped pvalue)`
- Manhattan x-axis: cumulative genomic position from `report_chr` and `pos`

### Report-stats summary result

- `reporting_row_count = 49,996`
- `lambda_gc = 1.1956701891725874`
- `median_observed_chisq = 0.5439539190928789`
- `median_expected_chisq_df1 = 0.454936423119572`
- `lambda_gc_from_zscore = 1.1956701891723625`
- p-value summary:
  - `non_missing_count = 49,996`
  - `min = 4.40712007876e-51`
  - `median = 0.460798697738`
  - `p01 = 0.00036707220955445`
  - `p05 = 0.0193452498056`
  - `p25 = 0.19779726723824997`
  - `p75 = 0.72695637932225`
  - `p95 = 0.9450326049465`
  - `p99 = 0.98891208463385`
  - `count_below_5e8 = 65`
  - `count_below_1e5 = 181`
- effect summary for `beta`:
  - `non_missing_count = 49,996`
  - `min = -0.127941689555`
  - `max = 0.129617447256`
  - `mean = 0.0002248171638367303`
  - `median = 0.0001469908386325`
  - `sd = 0.015308795409014546`
  - `p01 = -0.041000547191945`
  - `p05 = -0.023199935594675`
  - `p25 = -0.008253234651125`
  - `p75 = 0.008571376317005`
  - `p95 = 0.024182885308325`
  - `p99 = 0.042092097141245045`
- frequency summary for `effect_allele_frequency`:
  - `non_missing_count = 49,996`
  - `min = 0.0113026`
  - `max = 0.989988`
  - `mean = 0.6696918497919834`
  - `median = 0.7304615000000001`
  - `sd = 0.2556229953124449`
  - `p01 = 0.051909305`
  - `p05 = 0.16055975`
  - `p25 = 0.50178775`
  - `p75 = 0.88754675`
  - `p95 = 0.972858`
  - `p99 = 0.9859451`

### Report-stats artifact sizes

- report-stats JSON: `8,478` bytes
- QQ plot PNG: `64,357` bytes
- Manhattan plot PNG: `108,058` bytes
- effect-size distribution PNG: `38,323` bytes
- frequency distribution PNG: `39,583` bytes
- p-value distribution PNG: `30,998` bytes

### Operational caveats

- The helper consumes the existing validated subset artifacts only; it does not rerun the harmonization workflow
- The static plotting layer required an explicit `Agg` backend in this environment
- The final HTML/report-rendering layer is still intentionally absent after this step

## Validation Round

- Validation date: 2026-04-29
- Validator: Codex
- Validation stage: T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the operational local reference bundle, the runtime-safe study config, the existing realistic 50k GWAS subset, and the updated local runner with explicit review-table/report-contract outputs
- Test scenario: Add the next pre-reporting QC/review slice to the current dbSNP-enabled canonical-then-derived workflow and rerun the realistic 50k GWAS subset without changing workflow shape
- Expected behavior: The unchanged core workflow should still complete on the realistic 50k subset while now also emitting explicit review buckets/tables, report-facing chromosome normalization, effect/frequency semantics, and a defined future report contract in metadata
- Observed behavior: The updated run completed successfully, preserved the prior subset-scale dbSNP and liftover behavior, and emitted the new review/report-ready artifacts as intended
- Issues found:
  - Source build remains undeclared in the input materials, so the run still records an explicit `GRCh37` assumption for the reference-check step
  - The accepted GRCh37 dbSNP VCF still emits the same non-fatal parser warning pattern during annotation
  - The dbSNP VCF still uses RefSeq-style contigs even though annotation completed successfully against the current runner path
  - The realistic subset did not naturally exercise duplicate-variant or multiallelic-style review rows, so those new buckets were validated structurally rather than with populated real-data examples in this round
- Actions taken:
  - Extended `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py` with explicit report-ready chromosome fields, review-bucket assignment, review-table writing, effect/frequency semantics summaries, top-hit snapshot metadata, and a defined pre-reporting report contract
  - Kept `GWASLab` as the active primitive for canonical reference checks, rsID assignment, and derived liftover
  - Kept orchestration, v1 policy application, review-table emission, metadata contract, and report-facing normalization in local skill code
  - Reused the existing realistic 50k subset input, mapping, runtime-safe study config, and local reference bundle
- Outcome: pass_with_caveats
- Follow-up needed: The pre-reporting QC/review contract is now implemented and validated on realistic subset-scale input. The next useful step is the actual report-rendering layer over these emitted artifacts, unless full-scale dbSNP-enabled execution is intentionally prioritized first.

### Pre-reporting subset run inputs

- Runner: `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py`
- Input: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.subset50k.txt.gz`
- Mapping: `<COLLABORATOR_LEGACY_ROOT>/scripts/configs/validation/local_glaucoma_mtag_mapping.yaml`
- Study config: `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml`
- Reference bundle: `.agents/skills/gwas-harmonization/references/reference-bundle.local.yaml`
- Output directory: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1`

### Pre-reporting subset run result

- Input rows: `50,000`
- Canonical `GRCh37` harmonized rows: `50,000`
- Canonical `GRCh37` filtered rows: `49,996`
- Derived `GRCh38` harmonized rows: `50,000`
- Derived `GRCh38` filtered rows: `49,981`
- Derived unmapped rows: `15`

### Explicit v1 handling recorded by this run

- Duplicates
  - Detection rule: exact duplicate `report_variant_key = report_chr:pos:effect_allele:other_allele`
  - Harmonized output: retain
  - Filtered output: retain if no other QC failure applies
  - Observed on this subset: `0`
- Multiallelic-style records
  - Detection rule: rows flagged `qc_non_biallelic` or loci with more than one distinct allele pair at the same `report_locus_key`
  - Harmonized output: retain
  - Filtered output: retain if no other QC failure applies
  - Observed on this subset: `0`
- Allele/strand-ambiguous records
  - Detection rule: `A/T`, `T/A`, `C/G`, or `G/C` allele pairs
  - Harmonized output: retain
  - Filtered output: retain if no other QC failure applies
  - Observed on this subset: `7,657`
- Chromosome normalization
  - Report-facing field: `report_chr`
  - Supported values: `1..22`, `X`, `Y`, `MT`
  - Rule: strip optional `chr` prefix, uppercase sex chromosomes, normalize `M` to `MT`
- Effect semantics
  - Primary report-ready field: `beta`
  - Rule: use mapped `beta` when present; otherwise derive `beta = log(odds_ratio)` when a valid `odds_ratio` is available
  - Observed on this subset: `used_odds_ratio_count = 0`
- Frequency semantics
  - Primary report-ready field: `effect_allele_frequency`
  - Role: effect-allele frequency aligned to `effect_allele`
  - Source frequency column on this subset: `FRQ`

### Review bucket and table summary

- `dbsnp_mismatch`
  - Inclusion rule: `dbsnp_rsid_match_status == mismatch`
  - Row count: `1`
  - Table: `glaucoma-subset50k-prereporting-v1-canonical-grch37.review.dbsnp_mismatch.tsv.gz`
- `dbsnp_no_match`
  - Inclusion rule: `dbsnp_rsid_match_status == no_match`
  - Row count: `3`
  - Table: `glaucoma-subset50k-prereporting-v1-canonical-grch37.review.dbsnp_no_match.tsv.gz`
- `duplicate_variant`
  - Inclusion rule: exact duplicate `report_variant_key`
  - Row count: `0`
  - Table: `glaucoma-subset50k-prereporting-v1-canonical-grch37.review.duplicate_variant.tsv.gz`
- `multiallelic_style`
  - Inclusion rule: `qc_non_biallelic` or >1 distinct allele pair at the same `report_locus_key`
  - Row count: `0`
  - Table: `glaucoma-subset50k-prereporting-v1-canonical-grch37.review.multiallelic_style.tsv.gz`
- `strand_ambiguous`
  - Inclusion rule: `qc_strand_ambiguous == true`
  - Row count: `7,657`
  - Table: `glaucoma-subset50k-prereporting-v1-canonical-grch37.review.strand_ambiguous.tsv.gz`
- `derived_liftover_unmapped`
  - Inclusion rule: `gwaslab_status_after_liftover == UNMAPPED_LIFTOVER`
  - Row count: `15`
  - Table: `glaucoma-subset50k-prereporting-v1-canonical-grch37.review.derived_liftover_unmapped.tsv.gz`

### Report contract established by this run

- Run metadata fields
  - `run_id`
  - `started_at_utc`
  - `implementation_boundary`
  - `configs`
  - `references`
  - `tools`
- Study-context fields
  - `phenotype_name`
  - `study_type`
  - `ancestry_label`
  - `n_study`
- Source-build fields
  - `source_build_declared`
  - `source_build_assumption_for_reference_check`
- Required summary blocks
  - missingness summary for key fields
  - numeric sanity summary
  - dbSNP summary counts
  - duplicate summary
  - multiallelic-style summary
  - strand-ambiguity summary
  - derived-unmapped summary
  - effect semantics statement
  - frequency semantics statement
  - top-hit snapshot
- Future report plots declared
  - `qq_plot`
  - `lambda_gc`
  - `manhattan_plot`
  - `effect_size_distribution`
  - `frequency_distribution`

### Runtime and artifact summary

- `total_runtime_seconds = 97.161`
- `input_read_mapping_seconds = 0.229`
- `tabular_normalization_seconds = 0.867`
- `canonical_grch37_reference_seconds = 16.104`
- `dbsnp_annotation_seconds = 60.014`
- `derived_grch38_liftover_seconds = 0.863`
- `output_writing_seconds = 3.825`
- Artifact sizes:
  - canonical harmonized TSV.GZ: `3,286,277` bytes
  - canonical filtered TSV.GZ: `3,285,867` bytes
  - derived harmonized TSV.GZ: `3,402,317` bytes
  - derived filtered TSV.GZ: `3,399,712` bytes
  - metadata YAML: `14,854` bytes
  - QC metrics JSON: `4,019` bytes
  - QC steps TSV: `2,106` bytes
  - run log: `6,155` bytes

### Operational caveats

- The input study materials still do not declare source build, so the run records `source_build_assumption_for_reference_check = GRCh37`
- The GRCh37 dbSNP reference remains operational despite its RefSeq-style contigs
- The run emitted the same non-fatal parser warning pattern during dbSNP annotation:
  - `[W::vcf_parse_info] Extreme INFO/RS value encountered and set to missing at NC_000001.10:3566430`
- The updated run remained consistent with prior subset-scale dbSNP validations:
  - `49,996` confirmed rows, `1` mismatch row, `3` no-match rows, `0` backfilled rows
  - `15` derived unmapped rows
  - no duplicate or multiallelic-style rows were observed on this realistic subset

## Validation Round

- Validation date: 2026-04-29
- Validator: Codex
- Validation stage: T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the operational local reference bundle, the runtime-safe study config, the existing realistic 50k GWAS subset, and the current dbSNP-enabled canonical-then-derived runner
- Test scenario: Re-run the current dbSNP-enabled workflow on the existing realistic 50k GWAS subset in a fresh output root to validate the actual current implementation boundary on real data without changing workflow shape or reopening the full-file runtime path
- Expected behavior: The unchanged local workflow should complete on the realistic 50k subset, annotate rsIDs on canonical `GRCh37`, apply the explicit v1 dbSNP policy during QC/filtering, emit derived `GRCh38` outputs second, and preserve the established artifact contract and subset-scale behavior
- Observed behavior: The fresh real-data subset run completed successfully and behaved consistently with the current dbSNP-enabled workflow expectations: `49,996` confirmed rows, `1` mismatch row, `3` no-match rows, `0` backfilled rows, and `15` derived unmapped rows
- Issues found:
  - Source build remains undeclared in the input materials, so the run still records an explicit `GRCh37` assumption for the reference-check step
  - The accepted GRCh37 dbSNP VCF still emits the same non-fatal parser warning pattern during annotation
  - The dbSNP VCF still uses RefSeq-style contigs even though annotation completed successfully against the current runner path
  - dbSNP annotation remains the dominant runtime stage on this realistic subset path
- Actions taken:
  - Reused the unchanged runner `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py`
  - Reused the same realistic 50k subset input, mapping, runtime-safe study config, and local reference bundle that had already succeeded on this subset scale
  - Wrote a fresh artifact set under `gwas-harmonization-runs/glaucoma-subset50k-realdata-dbsnp/`
  - Recorded runtime, QC, and dbSNP summary outputs through the existing metadata and log contract
- Outcome: pass_with_caveats
- Follow-up needed: The dbSNP-enabled workflow is now well validated on realistic real-data subset scale. The main remaining functional gap is one full realistic run of the unchanged dbSNP-enabled path; broader future work beyond that is reporting/provenance polish rather than core subset-scale dbSNP behavior

### Real-data subset run inputs

- Runner: `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py`
- Input: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.subset50k.txt.gz`
- Mapping: `<COLLABORATOR_LEGACY_ROOT>/scripts/configs/validation/local_glaucoma_mtag_mapping.yaml`
- Study config: `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml`
- Reference bundle: `.agents/skills/gwas-harmonization/references/reference-bundle.local.yaml`
- Output directory: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k-realdata-dbsnp`

### Real-data subset run result

- Input rows: `50,000`
- Canonical `GRCh37` harmonized rows: `50,000`
- Canonical `GRCh37` filtered rows: `49,996`
- Derived `GRCh38` harmonized rows: `50,000`
- Derived `GRCh38` filtered rows: `49,981`
- Derived unmapped rows: `15`

### dbSNP outcome summary

- `confirmed_count = 49,996`
- `backfilled_count = 0`
- `mismatch_count = 1`
- `no_match_count = 3`
- `dbsnp_review_count = 4`

### QC summary

- `qc_total_rows = 50,000`
- `qc_passed_rows = 49,996`
- `qc_excluded_rows = 4`
- `qc_flagged_rows = 7,656`
- `missing_core_count = 0`
- `missing_se_count = 0`
- `strand_ambiguous_count = 7,657`

### Runtime and artifact summary

- `total_runtime_seconds = 90.182`
- `input_read_mapping_seconds = 0.23`
- `tabular_normalization_seconds = 0.861`
- `canonical_grch37_reference_seconds = 16.364`
- `dbsnp_annotation_seconds = 60.221`
- `derived_grch38_liftover_seconds = 0.875`
- `output_writing_seconds = 3.339`
- Artifact sizes:
  - canonical harmonized TSV.GZ: `2,866,469` bytes
  - canonical filtered TSV.GZ: `2,866,099` bytes
  - derived harmonized TSV.GZ: `2,973,353` bytes
  - derived filtered TSV.GZ: `2,971,009` bytes
  - metadata YAML: `6,238` bytes
  - QC metrics JSON: `3,702` bytes
  - QC steps TSV: `1,576` bytes
  - run log: `4,213` bytes

### Operational caveats

- The input study materials still do not declare source build, so the run records `source_build_assumption_for_reference_check = GRCh37`
- The GRCh37 dbSNP reference remains operational despite its RefSeq-style contigs
- The run emitted the same non-fatal parser warning pattern during dbSNP annotation:
  - `[W::vcf_parse_info] Extreme INFO/RS value encountered and set to missing at NC_000001.10:3566430`
- The run remained consistent with prior subset-scale dbSNP validations:
  - no true backfills were expected on this subset because the realistic subset input already carries populated `SNP` identifiers
  - the same small mismatch/no-match pattern remained bounded
  - the same `15` derived unmapped rows remained bounded

## Validation Round

- Validation date: 2026-04-29
- Validator: Codex
- Validation stage: T2
- Environment/backbone used: Repository consistency review against current skill files, local runner code, readiness gate behavior, and materialized run artifacts
- Test scenario: Reconcile the documented GWAS Harmonization lifecycle and validation record against the actual current repository state without changing workflow behavior
- Expected behavior: Skill metadata, validation notes, and history should match the actual implementation boundary and artifact state, with system-level changes limited to true contradictions only
- Observed behavior: The broader system remained stable except for two real contradictions in the registry/readme layer, while the skill records contained stale T0 labels, stale pre-readiness environment notes, and stale statements that two full local runs remained incomplete even though completed artifacts were present
- Issues found:
  - `SKILL.md` still labeled the skill as `draft` / `T0` despite executable readiness, working runner code, and multiple internal validation rounds
  - Older validation entries treated full local runs as permanently incomplete rather than explicitly incomplete only within the original observation windows
  - The current implementation derives `GRCh38` with `GWASLab.liftover()`, while parts of the skill design text still spoke as if `CrossMap` were already the implemented derived-build path
  - Some explanatory wording remained too tied to one internal study label instead of the general GWAS harmonization capability
- Actions taken:
  - Updated skill lifecycle state and validation summary to reflect `T2 Internal Validation`
  - Corrected stale full-run wording so the observation-window notes remain historically true without contradicting the completed artifact roots now present in the repository
  - Updated skill text to distinguish accepted design dependencies from the tool currently used in the implemented local runner
  - Limited system-level edits to the capability registry and the two readme statements that incorrectly claimed no real skill yet existed
- Outcome: pass_with_caveats
- Follow-up needed: The next validation step should be one full realistic run of the current dbSNP-enabled workflow so the full-scale validated path matches the current implemented runner boundary

## Validation Round

- Validation date: 2026-04-28
- Validator: Codex
- Validation stage: T1 to T2 transition
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the operational local reference bundle, the runtime-safe study config, and a deterministic 50k GWAS backfill-validation input derived from the already validated local subset
- Test scenario: Validate the executable dbSNP backfill policy at realistic subset scale without changing the canonical-then-derived workflow shape
- Expected behavior: Rows whose input rsIDs are intentionally blanked but whose coordinates and alleles remain unchanged should be backfilled from canonical GRCh37 dbSNP where possible, retained in filtered canonical output if otherwise valid, and still flow into derived GRCh38 output under the same policy boundaries
- Observed behavior: The realistic backfill-validation run completed successfully, all intentionally blanked previously confirmed rows were backfilled, and the existing mismatch/no-match filtering policy still behaved as intended
- Issues found:
  - The canonical QC summary still counts `499` missing-core rows because it reflects the original blank input rsID state before successful backfill clearing is applied to filtered-output eligibility
  - The derived `GRCh38` filtered output remains lower than the canonical filtered output because `15` rows still hit the known liftover-unmapped case
  - dbSNP annotation remains the dominant runtime stage on this local subset path
- Actions taken:
  - Derived a deterministic realistic backfill-validation input from the existing validated `subset50k` GWAS input
  - Blanked only the input `SNP` field for a controlled set of previously confirmed rows while leaving coordinates, alleles, and statistics unchanged
  - Reused the unchanged canonical-then-derived local runner and existing dbSNP policy implementation
- Outcome: pass_with_caveats
- Follow-up needed: The current backfill policy is strong enough to carry forward, but the next useful check is another realistic dataset or subset with a different identifier-completeness profile rather than more micro-tests

### Realistic backfill-validation input

- File: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/dbsnp-backfill-subset50k-input/gwas_dbsnp_backfill_subset50k.txt.gz`
- Source input: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.subset50k.txt.gz`
- Derivation method:
  - used the already validated glaucoma `subset50k` canonical harmonized output to identify rows with `dbsnp_rsid_match_status = confirmed`
  - selected every 100th confirmed row starting from the 100th confirmed row
  - blanked only the input `SNP` value for those selected rows in the original `subset50k` input
  - left coordinates, alleles, and all other study/statistical fields unchanged
- Rows modified deterministically: `499`
- Selection mode: deterministic, not random
- Purpose: exercise rsID backfilling at realistic subset scale while preserving the same GWAS structure, mapping, and study context as the validated subset workflow

### Realistic backfill-validation run result

- Input rows: `50,000`
- Canonical `GRCh37` harmonized rows: `50,000`
- Canonical `GRCh37` filtered rows: `49,996`
- Derived `GRCh38` harmonized rows: `50,000`
- Derived `GRCh38` filtered rows: `49,981`
- Derived unmapped rows: `15`
- dbSNP annotation summary:
  - `confirmed_count = 49,497`
  - `backfilled_count = 499`
  - `mismatch_count = 1`
  - `no_match_count = 3`
- QC summary:
  - `qc_total_rows = 50,000`
  - `qc_passed_rows = 49,996`
  - `qc_excluded_rows = 4`
  - `qc_flagged_rows = 7,656`
  - `dbsnp_review_count = 4`
  - `missing_core_count = 499`
- Stage timings:
  - `input_read_mapping_seconds = 0.181`
  - `tabular_normalization_seconds = 0.893`
  - `canonical_grch37_reference_seconds = 17.521`
  - `dbsnp_annotation_seconds = 64.202`
  - `derived_grch38_liftover_seconds = 0.819`
  - `output_writing_seconds = 3.351`
  - `total_runtime_seconds = 93.705`
- Policy behavior summary:
  - all `499` intentionally blanked previously confirmed rows were successfully backfilled
  - backfilled rows were retained in canonical filtered output when otherwise valid
  - the single `mismatch` row remained in harmonized output and was excluded from filtered output
  - the `3` `no_match` rows remained in harmonized output and were excluded from filtered output
- Operational note:
  - the accepted local GRCh37 dbSNP VCF remained usable despite the RefSeq-style contig caveat
  - the same non-fatal VCF parser warning pattern may still appear during dbSNP annotation without blocking completion

## Validation Round

- Validation date: 2026-04-28
- Validator: Codex
- Validation stage: T1 to T2 transition
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the operational local reference bundle, the runtime-safe generic study metadata, and a deterministic five-row GWAS validation input derived from the working subset
- Test scenario: Make the v1 dbSNP status policy executable and verify true rsID backfilling without changing the canonical-then-derived workflow shape
- Expected behavior: Rows with missing input rsIDs but valid coordinates/alleles should be backfilled from dbSNP on the canonical GRCh37 side, while mismatch and no-match rows should remain in the harmonized output but be excluded from the filtered output
- Observed behavior: The backfill-focused run completed successfully and exercised all four intended dbSNP statuses
- Issues found:
  - A row with `dbsnp_rsid_match_status = no_match` still retains `missing_core_fields` in `qc_dropped_reason` because the original input rsID remains blank and dbSNP could not backfill it
  - The derived `GRCh38` filtered output lost one otherwise valid confirmed row because that row also hit the known liftover-unmapped case
  - This slice still tests backfilling on a tiny deterministic input rather than a larger realistic missing-rsID dataset
- Actions taken:
  - Added an internal synthetic row identifier for missing-input-rsID rows before `GWASLab.assign_rsid()`
  - Preserved the original `snp_id` field and stored dbSNP-backed annotation separately in `dbsnp_rsid_grch37`
  - Implemented executable filtered-output policy for `mismatch` and `no_match`
  - Allowed truly backfilled rows to clear the `missing_core_fields` exclusion that was caused only by the originally blank rsID field
  - Added `dbsnp_review_status` and dbSNP-specific QC summary counts
- Outcome: pass_with_caveats
- Follow-up needed: Apply the same dbSNP policy to a larger missing-rsID validation input and decide whether any additional review policy is needed for rare `mismatch` rows

### Explicit v1 dbSNP status policy

- `confirmed`
  - Harmonized output: retain
  - Filtered output: retain if all other QC passes
  - QC flagging: no dbSNP-specific flag
  - Metadata counting: yes
  - Warning/review category: no
- `backfilled`
  - Harmonized output: retain
  - Filtered output: retain if all other QC passes
  - QC flagging: no dbSNP-specific failure; missing-core exclusion from the blank original rsID is cleared
  - Metadata counting: yes
  - Warning/review category: no
- `mismatch`
  - Harmonized output: retain
  - Filtered output: exclude
  - QC flagging: yes, `dbsnp_mismatch`
  - Metadata counting: yes
  - Warning/review category: `review_mismatch`
- `no_match`
  - Harmonized output: retain
  - Filtered output: exclude
  - QC flagging: yes, `dbsnp_no_match`
  - Metadata counting: yes
  - Warning/review category: `review_no_match`

### Backfill-focused test input

- File: `.agents/skills/gwas-harmonization/gwas_dbsnp_backfill_focus.tsv`
- Derivation method:
  - selected deterministic rows from the already validated local glaucoma `subset50k` input
  - preserved the original glaucoma subset header exactly
  - included:
    - `2` rows with blank `SNP` values but coordinates/alleles expected to backfill
    - `1` known mismatch row
    - `1` known no-match row with blank `SNP`
    - `1` intact confirmed row
- Purpose: exercise `confirmed`, `backfilled`, `mismatch`, and `no_match` in one small local input without changing the workflow shape

### Backfill-focused test run result

- Input rows: `5`
- Canonical `GRCh37` harmonized rows: `5`
- Canonical `GRCh37` filtered rows: `3`
- Derived `GRCh38` harmonized rows: `5`
- Derived `GRCh38` filtered rows: `2`
- Derived unmapped rows: `1`
- dbSNP annotation summary:
  - `confirmed_count = 1`
  - `backfilled_count = 2`
  - `mismatch_count = 1`
  - `no_match_count = 1`
- Stage timings:
  - `input_read_mapping_seconds = 0.004`
  - `tabular_normalization_seconds = 0.012`
  - `canonical_grch37_reference_seconds = 6.145`
  - `dbsnp_annotation_seconds = 0.146`
  - `derived_grch38_liftover_seconds = 0.311`
  - `output_writing_seconds = 0.01`
  - `total_runtime_seconds = 9.597`
- Canonical filtered retained rows:
  - `2` backfilled rows
  - `1` confirmed row
- Canonical filtered excluded rows:
  - `1` mismatch row with `qc_dropped_reason = dbsnp_mismatch`
  - `1` no-match row with `qc_dropped_reason = missing_core_fields;dbsnp_no_match`

## Validation Round

- Validation date: 2026-04-28
- Validator: Codex
- Validation stage: T1 to T2 transition
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, the operational local reference bundle, the runtime-safe glaucoma study config, and the validated `subset50k` glaucoma input
- Test scenario: Add the first dbSNP-backed canonical-build annotation step to the existing two-build subset workflow and rerun the glaucoma `subset50k` file
- Expected behavior: The canonical `GRCh37` path should enrich rows with coordinate-based dbSNP rsID confirmation/annotation, preserve the existing canonical-then-derived workflow shape, and expose any contig-style compatibility problems in the accepted local dbSNP resource
- Observed behavior: The subset run completed successfully with dbSNP-backed rsID confirmation/annotation, shared metadata now records dbSNP summary counts, and both canonical and derived outputs include dbSNP-backed fields
- Issues found:
  - The GRCh37 dbSNP VCF emits a non-fatal parser warning about an extreme INFO/RS value, but the annotation step still completes
  - A small number of variants do not map cleanly to the expected dbSNP rsID outcome on the subset: `1` mismatch and `3` no-match rows
  - This slice still does not exercise true rsID backfilling because the glaucoma subset already carries populated `SNP` identifiers
- Actions taken:
  - Added a GRCh37 dbSNP-backed annotation step using `GWASLab.assign_rsid()`
  - Added `dbsnp_rsid_grch37` and `dbsnp_rsid_match_status` to the run outputs
  - Recorded dbSNP annotation summary counts and timing in the shared metadata and run log
  - Preserved the original `snp_id` field rather than overwriting it
- Outcome: pass_with_caveats
- Follow-up needed: Decide the policy for the small set of `mismatch` and `no_match` rows, and then exercise the same logic on an input where rsID backfilling is actually needed

### dbSNP-backed glaucoma subset result

- Input rows: `50,000`
- Canonical `GRCh37` harmonized rows: `50,000`
- Canonical `GRCh37` filtered rows: `50,000`
- Derived `GRCh38` harmonized rows: `50,000`
- Derived `GRCh38` filtered rows: `49,985`
- Derived unmapped rows: `15`
- dbSNP annotation summary:
  - `confirmed_count = 49,996`
  - `mismatch_count = 1`
  - `backfilled_count = 0`
  - `no_match_count = 3`
- Example mismatch:
  - input `snp_id = rs1003081`
  - dbSNP annotation `dbsnp_rsid_grch37 = rs2133537217`
  - canonical coordinates `CHR=11`, `POS=118913993`
- Example no-match:
  - input `snp_id = rs10084916`
  - dbSNP annotation `dbsnp_rsid_grch37 = NA`
  - canonical coordinates `CHR=4`, `POS=41200698`
- Stage timings:
  - `input_read_mapping_seconds = 0.177`
  - `tabular_normalization_seconds = 0.888`
  - `canonical_grch37_reference_seconds = 15.082`
  - `dbsnp_annotation_seconds = 62.964`
  - `derived_grch38_liftover_seconds = 0.813`
  - `output_writing_seconds = 3.34`
  - `total_runtime_seconds = 90.54`
- Artifact root: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k`

## Validation Round

- Validation date: 2026-04-28
- Validator: Codex
- Validation stage: T1 observation-window note later reconciled at T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, passing Stage A readiness bundle, the runtime-safe glaucoma study config, and the full internal glaucoma GWAS file
- Test scenario: Re-run the full local workflow without redesign, but with lightweight stage-level timing added to the runner
- Expected behavior: The full-file local run should either complete with timing metadata or fail for a real operational reason while preserving the validated workflow shape
- Observed behavior: The second timed full-file attempt started cleanly but did not reach artifact writing or metadata emission within the original observed session window. Later repository state shows that the same timed output root did eventually complete and emit the expected artifacts.
- Issues found:
  - The local full-file path remained compute-bound for a long interval before output writing during the original observation window
  - The original observation window produced no final row counts or QC summary, but later repository state now supplies those completed artifacts and timings
  - A previously started full-file session was still alive, so the timed re-attempt had to use a fresh isolated output root to avoid collisions
- Actions taken:
  - Added lightweight timing instrumentation around input read/mapping, tabular normalization, canonical reference-check, derived liftover, and output writing
  - Re-ran the full file with the same mapping, same runtime-safe study config, same bundle, and same canonical-then-derived runner pattern
  - Isolated the timed re-attempt under `gwas-harmonization-runs/glaucoma-full-timed/`
- Outcome: pass_with_caveats
- Follow-up needed: Treat this entry as an observation-window checkpoint, not the final full-run verdict. The completed artifact root now exists, but that full-file path still does not exercise the dbSNP-enabled workflow.

### Timed full-file local attempt summary

- Runner: `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py`
- Input: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.txt.gz`
- Mapping: `<COLLABORATOR_LEGACY_ROOT>/scripts/configs/validation/local_glaucoma_mtag_mapping.yaml`
- Study config: `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml`
- Reference bundle: `.agents/skills/gwas-harmonization/references/reference-bundle.local.yaml`
- Output directory: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-full-timed`
- Wall-clock start time: `2026-04-28T02:06:59Z`
- Observation endpoint: `2026-04-28T02:38:32Z`
- Elapsed time observed without completion: `1893` seconds (`31m33s`)

### Later artifact reconciliation for the same timed output root

- Current repository state now shows completed artifacts for this run root:
  - canonical `GRCh37` harmonized output
  - canonical `GRCh37` filtered output
  - derived `GRCh38` harmonized output
  - derived `GRCh38` filtered output
  - shared metadata YAML
  - QC metrics JSON
  - QC steps TSV
- Completed timing metadata now recorded:
  - `total_runtime_seconds = 2668.163`
  - `input_read_mapping_seconds = 236.937`
  - `tabular_normalization_seconds = 482.201`
  - `canonical_grch37_reference_seconds = 166.176`
  - `derived_grch38_liftover_seconds = 329.801`
  - `output_writing_seconds = 621.483`
- Completed row counts now recorded:
  - canonical harmonized rows = `7,341,516`
  - canonical filtered rows = `7,341,516`
  - derived harmonized rows = `7,341,516`
  - derived filtered rows = `7,338,602`
  - derived unmapped rows = `2,914`

### Timed full-file artifact state at observation endpoint

- Existing artifact:
  - `glaucoma-full-timed-canonical-grch37.run.log`
- Not yet materialized:
  - canonical `GRCh37` harmonized output
  - canonical `GRCh37` filtered output
  - derived `GRCh38` harmonized output
  - derived `GRCh38` filtered output
  - shared metadata YAML
  - QC metrics JSON
  - QC steps TSV

## Validation Round

- Validation date: 2026-04-28
- Validator: Codex
- Validation stage: T1 observation-window note later reconciled at T2
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, passing Stage A readiness bundle, the runtime-safe glaucoma study config, and the full internal glaucoma GWAS file
- Test scenario: Reuse the exact validated subset workflow shape on the full `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.txt.gz` input and measure wall-clock runtime
- Expected behavior: The full-file local run should follow the same canonical `GRCh37` then derived `GRCh38` path as the subset run, emit the same artifact classes, and provide a concrete end-to-end runtime measurement
- Observed behavior: The full-file local attempt started cleanly but did not complete within the original observed session window. Later repository state shows that the same output root did eventually complete and emit the expected artifacts.
- Issues found:
  - The current local full-file path appears to spend a long uninterrupted interval in the heavy upstream portion of the workflow before any artifact-writing stage is reached
  - At the original observation cutoff, only the startup log existed, so no row-count or QC summary was available at that checkpoint
  - Later repository state now supplies the completed full-file row counts for this output root
- Actions taken:
  - Reused the same glaucoma mapping and runtime-safe study config as the successful subset run
  - Reused the same local reference bundle and the same canonical-then-derived workflow shape without redesign
  - Measured explicit wall-clock start time and observation-cutoff time for the local full-file attempt
- Outcome: pass_with_caveats
- Follow-up needed: Treat this entry as an observation-window checkpoint, not the final full-run verdict. The completed artifact root now exists, but that full-file path still does not exercise the dbSNP-enabled workflow.

### Full-file local attempt runtime summary

- Runner: `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py`
- Input: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.txt.gz`
- Mapping: `<COLLABORATOR_LEGACY_ROOT>/scripts/configs/validation/local_glaucoma_mtag_mapping.yaml`
- Study config: `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml`
- Output directory: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-full`
- Wall-clock start time: `2026-04-28T01:42:16Z`
- Observation cutoff time: `2026-04-28T02:00:38Z`
- Elapsed time observed without completion: `1102` seconds (`18m22s`)

### Full-file local attempt artifact state at cutoff

- Existing artifact:
  - `glaucoma-full-canonical-grch37.run.log`
- Not yet materialized at cutoff:
  - canonical `GRCh37` harmonized output
  - canonical `GRCh37` filtered output
  - derived `GRCh38` harmonized output
  - derived `GRCh38` filtered output
  - shared metadata YAML
  - QC metrics JSON
  - QC steps TSV

### Later artifact reconciliation for the same full-run output root

- Current repository state now shows completed artifacts for this run root:
  - canonical `GRCh37` harmonized output
  - canonical `GRCh37` filtered output
  - derived `GRCh38` harmonized output
  - derived `GRCh38` filtered output
  - shared metadata YAML
  - QC metrics JSON
  - QC steps TSV
- Completed row counts now recorded:
  - canonical harmonized rows = `7,341,516`
  - canonical filtered rows = `7,341,516`
  - derived harmonized rows = `7,341,516`
  - derived filtered rows = `7,338,602`
  - derived unmapped rows = `2,914`

## Validation Round

- Validation date: 2026-04-28
- Validator: Codex
- Validation stage: T1
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, passing Stage A readiness bundle, and a deterministic 50k subset of the internal glaucoma GWAS file
- Test scenario: Reuse the current canonical-then-derived local runner pattern on a realistic glaucoma subset before considering the full 7.34M-line input
- Expected behavior: The verified subset should run through the same two-build path as the controlled example, record the glaucoma study context in shared metadata, and surface any scaling or liftover issues before the full file is attempted
- Observed behavior: The subset verified correctly and the two-build run completed successfully after one narrow metadata-config workaround and one narrow unmapped-liftover handling fix
- Issues found:
  - The legacy glaucoma study YAML at `<COLLABORATOR_LEGACY_ROOT>/scripts/configs/validation/local_glaucoma_mtag_study.yaml` is not parseable by `PyYAML` because unquoted backticks appear in its `notes` list
  - The source build remains declared as `unknown`, so the run still records an explicit `GRCh37` assumption for the reference-check step
  - `GWASLab.liftover()` left `15` derived rows unmapped in the 50k subset, which now remain in the derived harmonized output as explicit `UNMAPPED_LIFTOVER` rows and are excluded from the derived filtered output
- Actions taken:
  - Verified the existing subset file instead of recreating it
  - Confirmed the subset contains the original header plus exactly `50,000` data rows
  - Confirmed the subset first data row matches original line 2 and the subset last data row matches original line 50,001
  - Added `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml` as a runtime-safe study metadata copy for this local subset run
  - Extended runner metadata to record explicit study-context fields
  - Updated the runner to mark unmapped derived rows as `UNMAPPED_LIFTOVER` and keep them out of the derived filtered output
- Outcome: pass_with_caveats
- Follow-up needed: The workflow is now good enough for a separate full-file attempt, but that next run should continue to track unmapped derived rows and the `unknown` source-build assumption explicitly

### Glaucoma subset verification method

- Verified file: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.subset50k.txt.gz`
- Verification checks:
  - file exists
  - header has `12` columns
  - total lines = `50,001`
  - data rows = `50,000`
  - header matches the original full file header
  - first subset data row matches original line 2
  - last subset data row matches original line 50,001

### Glaucoma subset run result

- Input rows: `50,000`
- Canonical `GRCh37` harmonized rows: `50,000`
- Canonical `GRCh37` filtered rows: `50,000`
- Derived `GRCh38` harmonized rows: `50,000`
- Derived `GRCh38` filtered rows: `49,985`
- Derived unmapped rows: `15`
- Canonical QC summary:
  - `missing_se_count = 0`
  - `qc_passed_rows = 50,000`
  - `qc_flagged_rows = 7,657`
  - `strand_ambiguous_count = 7,657`
- Canonical reference-check statuses observed:
  - `1980009`
  - `1980039`
- Derived liftover statuses observed:
  - `3880099`
  - `UNMAPPED_LIFTOVER`
- Artifact root: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/glaucoma-subset50k`
- Artifact set:
  - `glaucoma-subset50k-canonical-grch37.harmonized.tsv.gz`
  - `glaucoma-subset50k-canonical-grch37.filtered.tsv.gz`
  - `glaucoma-subset50k-derived-grch38.harmonized.tsv.gz`
  - `glaucoma-subset50k-derived-grch38.filtered.tsv.gz`
  - `glaucoma-subset50k-canonical-grch37.metadata.yaml`
  - `glaucoma-subset50k-canonical-grch37.qc_metrics.json`
  - `glaucoma-subset50k-canonical-grch37.qc_steps.tsv`
  - `glaucoma-subset50k-canonical-grch37.run.log`

## Validation Round

- Validation date: 2026-04-28
- Validator: Codex
- Validation stage: T1
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, passing Stage A readiness bundle, and the controlled public `GCST005038` input
- Test scenario: Extended the first executable implementation slice so the controlled example emits derived `GRCh38` outputs from the canonical `GRCh37` result
- Expected behavior: The existing canonical runner should add only the minimum additional logic needed to lift the canonical result to `GRCh38`, keep one shared metadata file, and preserve deterministic controlled-run outputs
- Observed behavior: The runner completed successfully and emitted both canonical `GRCh37` and derived `GRCh38` harmonized artifacts plus one shared metadata/provenance YAML
- Issues found:
  - The controlled example still declares source build as `unknown`, so the run still records an explicit `GRCh37` assumption for the reference-check step
  - Both controlled-example rows are still excluded under the current QC policy because `SE` remains missing
  - The controlled slice still does not exercise dbSNP-driven rsID logic
- Actions taken:
  - Extended `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py` to call `GWASLab.liftover()` after the canonical `GRCh37` path completed
  - Used the bundle-configured `GRCh37 -> GRCh38` chain and recorded the chain path explicitly in metadata and logs
  - Added deterministic derived-build outputs alongside the canonical outputs
  - Kept one shared metadata YAML file with separate `canonical_grch37` and `derived_grch38` sections
- Outcome: partial
- Follow-up needed: Decide the next implementation target after the controlled slice, likely either dbSNP-aware enrichment within the canonical path or the larger internal validation file once the current boundary is considered sufficient

### Canonical plus derived controlled-run result

- Input rows: `2`
- Harmonized canonical `GRCh37` rows: `2`
- Filtered canonical `GRCh37` rows: `0`
- Harmonized derived `GRCh38` rows: `2`
- Filtered derived `GRCh38` rows: `0`
- Liftover unmapped rows: `0`
- `GWASLab` status progression:
  - canonical initial: `1999999`
  - canonical after basic: `1980099`
  - canonical after reference check: `1980009`
  - derived after liftover: `3880099`
- Controlled-run artifact additions:
  - `gcst005038-derived-grch38.harmonized.tsv.gz`
  - `gcst005038-derived-grch38.filtered.tsv.gz`

## Validation Round

- Validation date: 2026-04-28
- Validator: Codex
- Validation stage: T1
- Environment/backbone used: Local Codex workspace with `.venv-gwas-harmonization`, passing Stage A readiness bundle, and the controlled public `GCST005038` input
- Test scenario: First executable implementation slice for the canonical `GRCh37` path using `<COLLABORATOR_LEGACY_ROOT>/scripts/gcst005038_example.tsv`
- Expected behavior: The runner should reuse the existing mapping and QC scaffold, delegate the first reference-aware primitive to `GWASLab`, and emit deterministic canonical `GRCh37` artifacts plus provenance for the controlled example
- Observed behavior: The runner completed end to end for the controlled example and emitted harmonized, filtered, QC, metadata, and log artifacts under `gwas-harmonization-runs/gcst005038-grch37/`
- Issues found:
  - The controlled example still declares source build as `unknown`, so the first implementation records an explicit `GRCh37` assumption for the reference-check step
  - Both controlled-example rows are missing `SE`, so the filtered output contains zero retained rows under the current QC policy
  - Derived `GRCh38` output is not yet implemented at this boundary
- Actions taken:
  - Added `.agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py` as the first canonical-path runner
  - Reused local `gwas_pipeline` mapping resolution, normalization, deterministic writing, and QC code
  - Delegated the first reference-aware primitive to `GWASLab.basic_check()` plus `GWASLab.check_ref()`
  - Captured `GWASLab` status progression from `1999999` to `1980099` to `1980009`
  - Wrote harmonized, filtered, QC metrics, QC steps, metadata, and run-log artifacts for the controlled example
- Outcome: partial
- Follow-up needed: Implement derived `GRCh38` output from the canonical result, then rerun the controlled example and proceed to the larger internal validation file

### First controlled canonical-run result

- Input rows: `2`
- Harmonized canonical `GRCh37` rows: `2`
- Filtered canonical `GRCh37` rows: `0`
- QC exclusion reason observed in both rows: `missing_se`
- Controlled-run artifact root: `<COLLABORATOR_LEGACY_ROOT>/agentic_system/gwas-harmonization-runs/gcst005038-grch37`
- Controlled-run artifact set:
  - `gcst005038-canonical-grch37.harmonized.tsv.gz`
  - `gcst005038-canonical-grch37.filtered.tsv.gz`
  - `gcst005038-canonical-grch37.metadata.yaml`
  - `gcst005038-canonical-grch37.qc_metrics.json`
  - `gcst005038-canonical-grch37.qc_steps.tsv`
  - `gcst005038-canonical-grch37.run.log`

## Validation Round

- Validation date: 2026-04-27
- Validator: Codex
- Validation stage: T0
- Environment/backbone used: Local Codex workspace with audited legacy scripts and public documentation review
- Test scenario: Design-time validation of the planned v1 workflow for public human GWAS harmonization, using the local `GCST005038` public example as the first concrete internal validation target
- Expected behavior: The design should define a narrow, executable v1 scope, clear dependency stack, canonical schema, reference bundle, and explicit first internal validation example
- Observed behavior: The design package defines those items, but the working environment does not yet confirm installation of the required external tools, reference bundle assets, and indexes required for build implementation
- Issues found:
  - Reference FASTA, dbSNP VCF/BCF, AF reference VCF/BCF, chain files, and required indexes are still not locally provisioned under the declared bundle root
  - Optional CLI tools `bcftools`, `bgzip`, and `tabix` remain unprovisioned
  - Importing `gwaslab` in the provisioned x86_64 environment emits non-fatal Arrow CPU-info warnings under the sandboxed runtime
- Actions taken:
  - Selected a Python-first v1 path centered on `GWASLab`
  - Chose `CrossMap` as the preferred liftover engine
  - Defined a canonical `GRCh37` internal build with derived `GRCh38` output
  - Defined the first internal validation example, dependency acceptance framework, and reference bundle specification
  - Added a dedicated readiness-check scaffold and a reference-bundle example metadata file for Stage A verification
  - Added a concrete local reference-bundle draft for Stage A provisioning and reran the readiness checker against it
  - Created `.venv-gwas-harmonization` with Python `3.12.4`
  - Installed `gwaslab`, `pandas`, `PyYAML`, `pysam`, `pyfaidx`, `bx-python`, `pyBigWig`, and `CrossMap`
  - Added `polars-runtime-compat` so `gwaslab` imports cleanly in the provisioned environment
  - Audited the local filesystem for reusable reference assets and updated the local bundle draft to use the `gwaslab`-bundled chain files
  - Inspected the local `reference` folder, tested candidate FASTA and VCF resources for basic usability, and updated the local bundle draft to reflect accepted, helper-only, and unresolved roles
  - Decompressed the local GRCh37 FASTA candidate into active form and verified it through `pyfaidx`
  - Verified presence of dbSNP `.tbi` indexes for both accepted dbSNP VCF bundle entries
  - Accepted the chromosome-split GRCh38 AF VCF set as the active v1 local strategy and updated the readiness checker to validate glob-based bundle entries
- Outcome: partial
- Follow-up needed: Provision the actual reference-bundle assets and indexes, then rerun Stage A in the dedicated environment

### Current Stage A bundle-fit result

Accepted and passing:

- `GRCh37` FASTA path and `.fai`
- `GRCh38` FASTA path and `.fai`
- `GRCh37` dbSNP VCF path
- `GRCh37` dbSNP VCF index
- `GRCh38` dbSNP VCF path
- `GRCh38` dbSNP VCF index
- `GRCh37` AF reference VCF path and index
- `GRCh38` AF chromosome-split VCF pattern and index pattern
- both chain-file paths

Rejected as active primary entries for now:

- `human_g1k_v37.fasta.gz` as the active compressed `GRCh37` FASTA entry

Helper-only or fallback resources:

- `snp151_hg19.txt.gz`
- `snp151_hg38.txt.gz`
- `chr_position_dbSNP_conversiontable_1000GPhase3.txt.gz`
- `RsMergeArch_b142.bcp.gz`
- `RsMergeArch_b146.bcp.gz`
- `RsMergeArch_b151.bcp.gz`

Redundant copies to ignore:

- files with suffixes such as `.1`

## Stage A: Readiness Verification

This stage must pass before any GWAS file is processed.

### Pre-run checklist

1. Python version is within the accepted range.
2. Required Python packages import successfully:
   - `gwaslab`
   - `pandas`
   - `yaml`
   - `pysam`
   - `pyfaidx`
3. Required CLI tools are available:
   - `CrossMap`
4. Optional CLI tools are available when the selected run profile depends on them:
   - `bcftools`
   - `bgzip`
   - `tabix`
5. Reference bundle paths resolve for:
   - `GRCh37` FASTA
   - `GRCh38` FASTA
   - dbSNP VCF/BCF for `GRCh37`
   - dbSNP VCF/BCF for `GRCh38`
   - AF reference VCF/BCF for `GRCh37`
   - AF reference VCF/BCF for `GRCh38`
   - `GRCh37 -> GRCh38` chain file
   - `GRCh38 -> GRCh37` chain file
6. Required indexes are present:
   - FASTA indexes
   - bgzip/tabix or BCF indexes for reference VCF/BCF assets
7. Configuration and output paths are writable and unambiguous.

### Stage A implementation entry point

- Preferred checker entry point: `.agents/skills/gwas-harmonization/scripts/readiness_check.py`
- Preferred bundle metadata template: `.agents/skills/gwas-harmonization/references/reference-bundle.example.yaml`
- Minimal invocation shape:

```bash
python .agents/skills/gwas-harmonization/scripts/readiness_check.py \
  --reference-bundle /absolute/path/to/reference-bundle.yaml \
  --output-dir /absolute/path/to/output \
  --require-cli bcftools \
  --require-cli bgzip \
  --require-cli tabix
```

### Expected fail-fast behavior

- If a required dependency is missing, stop before reading the input GWAS file.
- If a required reference asset or index is missing, stop before harmonization.
- If the build policy cannot be satisfied, stop before reference-based harmonization.
- If the reference-bundle metadata file cannot be parsed, stop before any asset-path checks.

## Stage B: Controlled Validation Run

- Dataset: [gcst005038_example.tsv](<COLLABORATOR_LEGACY_ROOT>/scripts/gcst005038_example.tsv)
- Source context: local materialized public GWAS example used in prior pipeline validation
- Why this example: small, public, reproducible, and already present locally

### Expected checkpoints

1. Input triage confirms a tabular public GWAS file with a resolvable mapping.
2. Format normalization produces the canonical headers and typed fields.
3. Dependency and tool verification confirms the required Python packages and `CrossMap` are available for the selected run profile.
4. Reference bundle verification confirms the presence of the required FASTA, reference VCF/BCF, AF reference VCF/BCF, chain files, and indexes.
5. Source build status is recorded explicitly, including whether the run is blocked, declared, or inferred.
6. Reference-based harmonization either:
   - aligns alleles and records no flips, or
   - performs justified flips with provenance
7. Canonical `GRCh37` harmonized output is emitted as the internal source of truth.
8. Derived `GRCh38` harmonized output is emitted from the canonical result.
9. QC identifies expected limitations instead of silently passing them.
10. Harmonized outputs, filtered outputs, metadata sidecar, and run log are emitted with deterministic naming.

### Current implementation status against Stage B

- Implemented now:
  - canonical `GRCh37` harmonized output
  - canonical `GRCh37` filtered output
  - derived `GRCh38` harmonized output
  - derived `GRCh38` filtered output
  - metadata sidecar
  - QC metrics and QC steps outputs
  - run log
- Implemented and validated now:
  - controlled public example run
  - realistic subset run
  - executable dbSNP confirmation and backfill policy on micro-test and realistic subset-scale inputs
  - completed non-dbSNP full-file local artifacts
- Not yet validated at full scale:
  - dbSNP-enabled execution on the full realistic local input

### Expected outputs

- One harmonized canonical `GRCh37` table
- One harmonized derived `GRCh38` table
- One filtered canonical `GRCh37` table, which may legitimately contain zero retained rows under the default policy
- One filtered derived `GRCh38` table when the derived build path succeeds
- One metadata sidecar describing build, references, tool versions, mapping, and QC policy
- One run log / provenance artifact
- One readiness-check transcript showing dependency, CLI, reference-bundle, and output-directory status

### Likely failure modes to watch for

- Build unknown or misdeclared
- Missing `SE` with no derivation path
- Allele/reference mismatch requiring unresolved flips
- Palindromic SNPs with insufficient AF evidence
- Missing rsID with unresolved coordinate-reference lookup
- Chromosome naming mismatch between input and references
- Missing reference bundle components
- Missing FASTA indexes
- Missing bgzip/tabix indexes for VCF/BCF assets
- Liftover losses or ambiguous mappings during `GRCh37 <-> GRCh38` conversion
- Reference-bundle metadata present but inconsistent with the actual filesystem layout

## Stage C: Realistic Internal Validation Run

- Dataset: [out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.txt.gz](<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.txt.gz)
- Source context: larger local GWAS summary-statistics file previously used in exploratory pipeline validation
- Why this example: exercises the same workflow under more realistic size, heterogeneity, and operational stress

### What this run adds beyond the controlled example

1. Larger file size and more realistic runtime characteristics.
2. Greater risk of metadata gaps, build ambiguity, and heterogeneous statistics.
3. Better evidence on throughput, memory behavior, logging discipline, and failure reporting.

### Expected outputs

- One harmonized canonical `GRCh37` table
- One harmonized derived `GRCh38` table when the source build can be handled cleanly
- Filtered outputs for both builds when the workflow completes
- One metadata sidecar with explicit build-handling rationale
- One run log and QC metrics bundle
- One readiness-check transcript retained alongside the run notes

### Additional stress and failure points to watch for

- Build remains unknown or undocumented in source materials
- Larger counts of ambiguous or unresolved alleles
- Memory or runtime issues during normalization or harmonization
- Liftover failures at scale
- Unexpected duplicate-variant behavior
- Incomplete or inconsistent study-level metadata

### Evidence from this run that supported transition beyond T1

- Successful production of canonical `GRCh37` output with explicit provenance
- Successful derivation of `GRCh38` output from the canonical result
- Clear logging of dropped, flagged, unresolved, and lifted-over variants
- No hidden dependency or reference-path failures during execution

## Transition Criteria Before T1 Built

- `GWASLab`, `CrossMap`, and the supporting Python environment are installed and verified in the dedicated local environment
- The current local reference bundle resolves through the dedicated readiness checker
- Canonical output schema and metadata sidecar are implemented in code rather than design only
- The code path generates both canonical `GRCh37` and derived `GRCh38` outputs
- Internal validation has completed on the controlled example and realistic local subset
- The skill is now beyond T1 and currently sits in `T2 Internal Validation`
