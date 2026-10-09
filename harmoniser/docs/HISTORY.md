# History

Use dated entries to record meaningful changes to the skill. Keep entries concise, factual, and easy to diff.

## 2026-05-12

- Change: Placed further GWAS Harmonization validation activity on hold.
- Rationale: Remaining full-scale validation is constrained by laptop resources, so development focus is shifting to a new skill for converting existing skills into PBS-ready HPC pipelines.
- Validation impact: Existing T2 internal validation evidence remains the current evidence base, but no additional local validation or validation-tier promotion should be claimed while the hold is active.
- Compatibility notes: No harmonization code, QC policy, artifact contract, or report-generation behavior changed.
- Decision notes:
  - The next development focus is an HPC pipeline-conversion skill.
  - The intended architecture keeps Codex CLI as the local planner/code agent.
  - A secure MCP bridge should expose controlled HPC actions for inspection, staging, PBS script generation, job submission, monitoring, log retrieval, and result synchronization.
  - The MCP/HPC bridge must not store or receive HPC passwords; SSH access should use a configured host alias with SSH keys, ssh-agent, macOS Keychain, or 1Password SSH agent.

## 2026-04-30

- Change: Added exact runtime and package version capture to the emitted harmonization metadata, report-statistics JSON, and final HTML report provenance section without changing harmonization behavior.
- Rationale: The workflow already emitted paths, row accounting, semantics, and artifact provenance, but exact Python/package versions were still missing from the run contract and the final report.
- Validation impact: The current local stack now records exact Python and package versions for the harmonization path, the report-statistics helper, and the HTML report assembler in the emitted provenance artifacts.
- Compatibility notes: No scientific logic changed. Row filtering, dbSNP policy, report statistics definitions, and HTML content apart from version/provenance display remain unchanged.
- Decision notes:
  - Updated `run_canonical_grch37.py` to emit `runtime_environment` in metadata YAML
  - Updated `generate_report_stats_plots.py` to emit its own runtime environment plus the upstream harmonization runtime block in `report_stats.json`
  - Updated `assemble_html_report.py` to render a `Version Provenance` table from emitted artifact metadata plus the active HTML assembly environment
  - Validated on a fresh realistic `50k` subset run under `gwas-harmonization-runs/glaucoma-subset50k-version-provenance/`
  - Captured exact versions during validation: Python `3.12.4`, `gwaslab 4.1.6`, `pandas 2.3.3`, `PyYAML 6.0.3`, `pysam 0.22.1`, `pyfaidx 0.9.0.4`, `numpy 1.26.4`, `scipy 1.17.1`, `matplotlib 3.8.4`

## 2026-04-30

- Change: Wrapped up the skill documentation with one explicit standard local usage pattern and one Obsidian-facing documentation layer tied back to the repository as source of truth.
- Rationale: The skill implementation and validation record were already mature enough to use, but the standard execution path, artifact contract, and current caveats were still spread across multiple sections rather than documented as one normal usage pattern for future reuse.
- Validation impact: No harmonization logic changed. The update improves usability and navigation only by making the current validated workflow boundary, inputs, outputs, caveats, and next expected improvements easier to follow.
- Compatibility notes: No broader system files changed. The repository remains the operational source of truth, and the Obsidian notes are a human-facing navigation layer only.
- Decision notes:
  - Added explicit `Current Validation State`, `Standard Local Usage Pattern`, `Provenance And Validation Expectations`, and `Next Likely Improvements` sections to `SKILL.md`
  - Kept the standard usage path aligned with the current helper stack: `readiness_check.py`, `run_canonical_grch37.py`, `generate_report_stats_plots.py`, and `assemble_html_report.py`
  - Documented canonical-versus-derived output roles and the current report artifact contract directly in the skill note
  - Added Obsidian notes with the skill name in each filename for capability overview, skill summary, standard usage, validation status, and index-style navigation

## 2026-04-29

- Change: Ran the full current local GWAS harmonization and reporting stack end to end on the realistic `pval_lt_0.05` local test input and refreshed the HTML report layer so its scope note is derived from the current run artifacts rather than the older validated 50k subset run.
- Rationale: The skill already had validated subset-scale harmonization, dbSNP policy, pre-reporting QC/review outputs, report statistics, and HTML report assembly, so the next practical check was one realistic end-to-end local test on a larger filtered real-data input using the unchanged current workflow path.
- Validation impact: The skill now has a completed end-to-end local run covering harmonization, dbSNP annotation/policy, derived `GRCh38`, review tables, report statistics/static plots, and final HTML report assembly on `679,932` input rows from `out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.pval_lt_0.05.txt.gz`.
- Compatibility notes: No broader system files changed and no new packages were installed. The workflow shape is unchanged: canonical `GRCh37` remains the reporting source of truth, `GRCh38` remains derived, and the reporting layer remains downstream of emitted artifacts.
- Decision notes:
  - Input used: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.pval_lt_0.05.txt.gz`
  - Output root: `gwas-harmonization-runs/glaucoma-pval-lt-0-05-e2e/`
  - Harmonization result: `679,932` canonical harmonized, `679,877` canonical filtered, `679,932` derived harmonized, `679,699` derived filtered, `179` derived liftover-unmapped
  - dbSNP summary: `679,877` confirmed, `0` backfilled, `11` mismatch, `44` no-match
  - Review bucket counts: `102,819` strand-ambiguous, `179` derived liftover-unmapped, `11` dbSNP mismatch, `44` dbSNP no-match, `0` duplicate, `0` multiallelic-style
  - Report statistics result: `reporting_row_count = 679,877`, `lambda_gc = 12.987848503958297`, `min_p = 1.67554025554e-149`, `count_p_lt_5e8 = 20,800`, `count_p_lt_1e5 = 43,853`
  - HTML report output: `gwas-harmonization-runs/glaucoma-pval-lt-0-05-e2e/glaucoma-pval-lt-0-05-e2e-canonical-grch37.report.html`
  - Report-layer fix: replaced the stale hard-coded validated-subset note with a run-derived scope statement tied to the actual input path and reporting row count

## 2026-04-29

- Change: Verified the HTML report provenance against the real validated 50k subset artifacts and refined the report presentation without changing any underlying harmonization values.
- Rationale: The first HTML report layer was scientifically correct, but the Manhattan figure, figure interaction, and wide-table handling still needed a clearer scientific presentation.
- Validation impact: The report now states its validated subset scope more explicitly, uses a larger dedicated Manhattan section, supports click-to-expand figure viewing, and keeps wide tables inside the report boundary with horizontal scrolling.
- Compatibility notes: No harmonization rerun was performed. The report remained bound to the existing `glaucoma-subset50k-prereporting-v1` artifact set, and the refreshed Manhattan assets were regenerated from the same canonical filtered subset data only.
- Decision notes:
  - Provenance re-check result: no sourcing mismatch found; the HTML report still matches the validated 50k subset artifact root and its summary values
  - Regenerated figure assets: higher-resolution Manhattan PNG plus new Manhattan SVG from the same `report_stats` input boundary
  - Added simple scientific-friendly zoom behavior via a lightweight modal and open-in-new-tab links
  - Wrapped HTML tables in scroll containers so wide tables such as the top-hit snapshot remain inside the report boundary

## 2026-04-29

- Change: Added the first final HTML report assembly layer and generated a styled static HTML report from the existing validated 50k subset artifacts.
- Rationale: The metadata contract, review buckets, statistics JSON, and static plots were already present, so the next narrow step was one reproducible assembly layer that turns those emitted artifacts into a readable scientific report without rerunning harmonization.
- Validation impact: The skill now emits a complete HTML report file that embeds the static plots, summarizes the canonical filtered dataset, records current warnings/review buckets, and preserves provenance links back to the source artifacts.
- Compatibility notes: No new packages were required. The report assembler uses the existing Python stack plus the standard library and keeps all report inputs downstream of the validated artifact root.
- Decision notes:
  - Added helper script: `.agents/skills/gwas-harmonization/scripts/assemble_html_report.py`
  - Final HTML report output: `gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1/glaucoma-subset50k-prereporting-v1-canonical-grch37.report.html`
  - Report assembly used existing `report_stats.json`, metadata YAML, review-table metadata, and static PNG plots only
  - No templating package was installed; inline CSS plus `pandas.to_html()` was sufficient for v1
  - HTML report size: `23,521` bytes

## 2026-04-29

- Change: Added the first skill-local report-statistics-and-static-plots helper and ran it against the validated real-data 50k subset artifact set.
- Rationale: The report contract and review buckets were already in place, so the next smallest useful reporting slice was to generate exact statistics and static plot artifacts from the canonical filtered output without building the final HTML layer yet.
- Validation impact: The skill now emits a machine-readable report-stats JSON plus static `QQ`, `Manhattan`, effect-distribution, frequency-distribution, and p-value-distribution plots from existing validated artifacts.
- Compatibility notes: The helper stays Python-first and uses the already accepted local stack: `pandas`, `numpy`, `scipy`, and `matplotlib`. `GWASLab` plotting remains optional reference/fallback only, not the primary report engine.
- Decision notes:
  - Added helper script: `.agents/skills/gwas-harmonization/scripts/generate_report_stats_plots.py`
  - Reporting dataset used: canonical `GRCh37` filtered output only
  - Exact `lambda_gc` formula now recorded and implemented with `scipy.stats.chi2.isf()` and `scipy.stats.chi2.ppf()`
  - First report-stats result on the validated subset: `reporting_row_count = 49,996`, `lambda_gc = 1.1956701891725874`
  - Added an explicit non-interactive `Agg` backend and skill-local `MPLCONFIGDIR` handling so static plot generation remains stable in the local agent environment

## 2026-04-29

- Change: Added the first explicit pre-reporting QC/review slice to the local runner and validated it on the existing realistic 50k GWAS subset.
- Rationale: The core local harmonization path was already working, but the skill still needed explicit review buckets, review tables, report-facing chromosome normalization, and report-ready effect/frequency semantics before any later reporting layer could be built cleanly.
- Validation impact: The runner now emits review tables for dbSNP mismatch/no-match, derived liftover-unmapped rows, duplicate variants, multiallelic-style rows, and strand-ambiguous rows, plus a defined pre-reporting metadata/report contract. The realistic 50k subset completed successfully with the new review layer active.
- Compatibility notes: The workflow shape is unchanged. `GRCh37` remains canonical, `GRCh38` remains derived, `GWASLab` remains the active primitive for reference checks, rsID assignment, and liftover, and the new behavior stays skill-local rather than system-level.
- Decision notes:
  - Fresh output root: `gwas-harmonization-runs/glaucoma-subset50k-prereporting-v1/`
  - Real-data subset result: `50,000` canonical harmonized, `49,996` canonical filtered, `50,000` derived harmonized, `49,981` derived filtered, `15` derived unmapped
  - Review tables populated on this subset: `1` dbSNP mismatch row, `3` dbSNP no-match rows, `7,657` strand-ambiguous rows, and `15` derived liftover-unmapped rows
  - Review tables implemented but unpopulated on this subset: duplicate-variant (`0`) and multiallelic-style (`0`)
  - Effect semantics recorded for report-ready use: primary effect field `beta`
  - Frequency semantics recorded for report-ready use: primary frequency field `effect_allele_frequency`
  - Runtime summary: `97.161` total seconds with dbSNP annotation still dominant at `60.014` seconds

## 2026-04-29

- Change: Re-ran the current dbSNP-enabled local workflow on the existing realistic 50k GWAS subset in a fresh output root to record a clean real-data validation round for the actual current implementation boundary.
- Rationale: The dbSNP-enabled path is now part of the real current skill, so it needed one explicit real-data subset-scale validation round that reflects the current canonical-first, dbSNP-aware, derived-second workflow without reopening the full-file runtime question.
- Validation impact: The real-data 50k subset run completed successfully with the current explicit dbSNP policy applied, confirming stable behavior for `confirmed`, `mismatch`, and `no_match` cases on realistic input and preserving the same downstream derived-build behavior seen in prior subset-scale runs.
- Compatibility notes: The workflow shape is unchanged. `GRCh37` remains canonical, `GRCh38` remains derived, the local GRCh37 dbSNP VCF remains operational despite its RefSeq-style contigs, and source-build provenance remains explicitly recorded as an unresolved `GRCh37` assumption.
- Decision notes:
  - Fresh output root: `gwas-harmonization-runs/glaucoma-subset50k-realdata-dbsnp/`
  - Real-data subset result: `50,000` canonical harmonized, `49,996` canonical filtered, `50,000` derived harmonized, `49,981` derived filtered, `15` derived unmapped
  - dbSNP summary: `49,996` confirmed, `0` backfilled, `1` mismatch, `3` no-match
  - QC summary: `49,996` passed, `4` excluded, `7,656` flagged, `4` dbSNP review rows
  - Runtime summary: `90.182` total seconds with dbSNP annotation still dominant at `60.221` seconds
  - A non-fatal VCF parser warning reappeared during dbSNP annotation and did not block completion

## 2026-04-29

- Change: Reconciled stale skill records against the current repository artifacts and corrected lifecycle state, validation state, and full-run status documentation without changing workflow behavior.
- Rationale: The repository now contains finished local artifacts and executable validation slices that had outgrown several older T0 and observation-window notes.
- Validation impact: The skill record now reflects the true current state: active `T2 Internal Validation`, operational local readiness, completed full-file non-dbSNP artifacts, and subset-scale dbSNP policy validation.
- Compatibility notes: No workflow logic changed. Corrections are documentation-only and preserve the same canonical-first, derived-second local implementation boundary.
- Decision notes:
  - Confirmed that `gwas-harmonization-runs/glaucoma-full/` and `gwas-harmonization-runs/glaucoma-full-timed/` both contain completed artifact sets even though earlier notes captured only incomplete observation windows.
  - Preserved the original 2026-04-28 observation-window facts while removing claims that those runs remained permanently incomplete.
  - Kept unresolved items explicit: source-build assumptions remain recorded, bundle provenance remains partly unpinned, and full-scale dbSNP-enabled execution is still not validated.

## 2026-04-28

- Change: Validated the dbSNP backfill policy at realistic subset scale by deriving a deterministic missing-rsID input from the working 50k GWAS subset and rerunning the unchanged two-build local workflow.
- Rationale: The five-row backfill micro-test proved that the policy worked in principle, but the next useful check was whether the same policy still behaved correctly when hundreds of rsIDs were missing inside an otherwise realistic subset-sized run.
- Validation impact: The backfill policy is now exercised on `50,000` rows with `499` intentionally blanked rsIDs, and the resulting run records large-scale `confirmed`, `backfilled`, `mismatch`, and `no_match` counts in the normal metadata/QC outputs.
- Compatibility notes: The workflow shape is unchanged. The run stays canonical-first, derived-second, local-first, and uses the same accepted local GRCh37 dbSNP VCF despite its RefSeq-style contigs.
- Decision notes:
  - Derived input: `gwas-harmonization-runs/dbsnp-backfill-subset50k-input/gwas_dbsnp_backfill_subset50k.txt.gz`
  - Derivation rule: from the already validated glaucoma `subset50k` run, select every 100th `confirmed` row starting with the 100th confirmed row and blank only the input `SNP` value for those rows.
  - Rows modified deterministically: `499`
  - Realistic backfill result: `49,497` confirmed, `499` backfilled, `1` mismatch, `3` no-match
  - Canonical filtered rows: `49,996`
  - Derived filtered rows: `49,981`
  - dbSNP annotation remained the dominant stage at `64.202` seconds out of `93.705` total seconds.

## 2026-04-28

- Change: Defined and implemented the first explicit v1 dbSNP status policy and exercised true rsID backfilling on a deterministic local five-row GWAS validation input.
- Rationale: The previous subset slice proved that canonical GRCh37 dbSNP-backed annotation was operational, but it had not yet exercised true backfilling and it did not yet make the mismatch/no-match policy executable.
- Validation impact: The runner now enforces an explicit filtered-output policy for dbSNP statuses and the backfill-focused test input demonstrates all four intended categories: `confirmed`, `mismatch`, `backfilled`, and `no_match`.
- Compatibility notes: The workflow shape is unchanged. The new behavior remains canonical-first, derived-second, and local-first. The accepted local GRCh37 dbSNP VCF is still used despite its RefSeq-style contigs.
- Decision notes:
  - Added an internal synthetic identifier for rows with missing input rsIDs so `GWASLab.assign_rsid()` can annotate by coordinates without overwriting the original `snp_id` field.
  - Implemented the v1 filtered-output policy:
    - `confirmed`: retain in harmonized and filtered outputs
    - `backfilled`: retain in harmonized and filtered outputs
    - `mismatch`: retain in harmonized output, exclude from filtered output
    - `no_match`: retain in harmonized output, exclude from filtered output
  - Added `dbsnp_review_status` plus dbSNP-aware `qc_dropped_reason` handling so mismatch/no-match rows trigger explicit review categories.
  - The deterministic backfill-focused test input produced `2` backfilled rows, `1` confirmed row, `1` mismatch row, and `1` no-match row.

## 2026-04-28

- Change: Added the first dbSNP-backed annotation step to the canonical `GRCh37` path and validated it on the working glaucoma `subset50k` workflow.
- Rationale: The reference bundle already included accepted local dbSNP resources, but the skill had not yet exercised them. The smallest useful next step was rsID confirmation/annotation on the canonical build without changing the workflow shape.
- Validation impact: The glaucoma `subset50k` run now records `dbsnp_rsid_grch37` plus `dbsnp_rsid_match_status` in the canonical and derived outputs, and logs dbSNP confirmation/mismatch/no-match counts in shared metadata.
- Compatibility notes: `GWASLab.assign_rsid()` worked against the accepted local GRCh37 dbSNP VCF even though that VCF uses RefSeq-style contigs. One non-fatal VCF parser warning appeared, but annotation still completed successfully.
- Decision notes:
  - The cleanest extension point was after canonical `GRCh37` reference checking and before QC, so dbSNP-backed annotation could enrich the canonical frame and flow through to both canonical and derived outputs.
  - This slice confirms and annotates rsIDs; it does not overwrite the original `snp_id` field.
  - On the glaucoma `subset50k` run, dbSNP annotation produced `49,996` confirmations, `1` mismatch, `0` backfills, and `3` no-match cases.
  - The local GRCh37 dbSNP resource is operationally usable for this skill slice despite the contig-style caveat.

## 2026-04-28

- Change: Added lightweight stage-timing instrumentation to the local runner and re-attempted the full realistic local file in a fresh isolated output root.
- Rationale: After the first full-file local attempt was stopped before completion, the next narrow step was to keep the same workflow shape but capture better runtime evidence if the run finished.
- Validation impact: At the recorded observation endpoint the timed run had not yet completed, so that observation window was inconclusive. The repository now also contains the later completed artifact set and flushed timing metadata for the same timed output root.
- Compatibility notes: The workflow shape did not change. The timed attempt reused the same mapping, the same runtime-safe study config, the same local reference bundle, and the same canonical-then-derived logic.
- Decision notes:
  - Timed full-run output root: `gwas-harmonization-runs/glaucoma-full-timed/`
  - Wall-clock start time observed: `2026-04-28T02:06:59Z`
  - Observation endpoint recorded at: `2026-04-28T02:38:32Z`
  - Elapsed time observed without completion: `1893` seconds (`31m33s`)
  - At the observation endpoint, the isolated output root still contained only the startup run log and had not yet emitted harmonized, filtered, metadata, or QC artifact files.
  - Later repository state confirms that this timed run did finish and emitted complete artifacts with `2668.163` total runtime seconds.

## 2026-04-28

- Change: Attempted the current two-build local runner on the full realistic local GWAS file without changing the validated subset workflow shape, and measured the resulting wall-clock behavior.
- Rationale: After the controlled example and the 50k subset succeeded, the next operational question was whether the same local-first pattern could complete the full 7.34M-line file in practice.
- Validation impact: At the recorded observation cutoff the run had not yet completed, so that observation window was inconclusive. The repository now also contains the later completed artifact set for this output root.
- Compatibility notes: The attempt used the same local reference bundle, the same runtime-safe study config, the same mapping, and the same canonical-then-derived build logic as the successful subset run.
- Decision notes:
  - Full input used: `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.txt.gz`
  - Runtime-safe study config reused: `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml`
  - Wall-clock start time observed: `2026-04-28T01:42:16Z`
  - Observation cutoff reached at: `2026-04-28T02:00:38Z`
  - Elapsed time observed without completion: `1102` seconds (`18m22s`)
  - At cutoff, only the startup log existed and the runner had not yet emitted harmonized, filtered, metadata, or QC artifact files.
  - Later repository state confirms that this run did finish and emitted complete canonical and derived artifacts, so the cutoff note should be read as an observation-window limit rather than a permanent failure.

## 2026-04-28

- Change: Ran the existing two-build local runner on a deterministic 50k subset of the larger internal glaucoma GWAS file and confirmed that the runner pattern holds on a realistic nontrivial input.
- Rationale: The full 7.34M-line glaucoma file is too large for the next immediate validation step, so the next safe move was to test the same local runner pattern on a bounded but realistic subset first.
- Validation impact: The verified subset now has canonical `GRCh37` and derived `GRCh38` run artifacts under `gwas-harmonization-runs/glaucoma-subset50k/`, plus shared metadata, QC metrics, QC steps, and a run log.
- Compatibility notes: The run remains local-first and generic. No glaucoma-specific harmonization logic was added. One runtime-safe study-config copy was added inside the repo because the legacy glaucoma study YAML outside the repo is malformed.
- Decision notes:
  - Accepted `<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.subset50k.txt.gz` after verifying that it preserves the original header, contains exactly 50,000 data rows, matches original line 2 as its first data row, and matches original line 50,001 as its last data row.
  - Reused `local_glaucoma_mtag_mapping.yaml` without modification.
  - Added `.agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml` as a runtime-safe metadata copy instead of editing the malformed legacy study YAML outside the repo.
  - Fixed one narrow runner issue so unmapped derived rows are recorded as `UNMAPPED_LIFTOVER` and excluded from the derived filtered output.
  - The subset run completed with `50,000` canonical harmonized rows, `50,000` canonical filtered rows, `50,000` derived harmonized rows, `49,985` derived filtered rows, and `15` explicit derived unmapped rows.

## 2026-04-28

- Change: Extended the controlled runner to emit derived `GRCh38` outputs from the canonical `GRCh37` result via `GWASLab.liftover()`.
- Rationale: The next narrow implementation step after the canonical slice was to make the second required build real without turning `GRCh38` into a parallel independent path.
- Validation impact: The controlled public example now emits both canonical `GRCh37` and derived `GRCh38` harmonized artifacts plus one shared metadata sidecar with build-specific sections.
- Compatibility notes: The derivation uses the bundle-configured `GRCh37 -> GRCh38` chain and remains local-first. `GRCh38` is still derived only after the canonical path completes.
- Decision notes:
  - The cleanest extension point was after canonical QC, using the existing `Sumstats` object to liftover the already normalized canonical rows.
  - The shared metadata file now records separate `canonical_grch37` and `derived_grch38` sections rather than pretending both builds are equivalent implementation paths.
  - The controlled example still yields zero filtered rows for both builds because both rows remain excluded for `missing_se`.
  - The dbSNP bundle entries remain provisioned but are still not exercised in this minimal slice.

## 2026-04-28

- Change: Implemented the first executable canonical `GRCh37` runner for the controlled `GCST005038` example and produced deterministic local artifacts.
- Rationale: Stage A now passes fully, so the next smallest useful implementation slice is a local canonical-path run that reuses existing mapping and QC code while delegating the first reference-aware check to `GWASLab`.
- Validation impact: The controlled public example now runs end to end through local normalization, `GWASLab.basic_check()`, `GWASLab.check_ref()`, local QC, and artifact emission.
- Compatibility notes: This slice remains local-first, assumes `GRCh37` for the reference-check step when the study metadata still declares build as `unknown`, and does not yet implement derived `GRCh38` output.
- Decision notes:
  - Reused local `gwas_pipeline` logic first for mapping resolution, tabular normalization, deterministic writing, and QC metrics/reporting.
  - Used `GWASLab.check_ref()` as the first reference-aware harmonization primitive instead of reimplementing reference checks locally.
  - Wrote artifacts under `gwas-harmonization-runs/gcst005038-grch37/` instead of a hidden skill subdirectory after the first output-path attempt hit a permissions problem.
  - The filtered output currently contains zero retained rows because both controlled-example rows are missing `SE` under the current QC policy.
  - Derived `GRCh38` output remains intentionally unimplemented at this boundary.

## 2026-04-27

- Change: Created the initial `T0 Design` package for `GWAS Harmonization`.
- Rationale: This is the first repeated, high-value capability selected for skill development under the new governance system.
- Validation impact: No executable skill exists yet; internal validation remains planned rather than completed.
- Compatibility notes: Design is Python-first and references `GWASLab` plus `CrossMap`, with optional comparator use of `MungeSumstats`.
- Decision notes: `GRCh37` is the canonical internal build for v1, `GRCh38` is derived from it, and `GWAS-VCF` is excluded from v1.

## 2026-04-27

- Change: Refined the T0 design to formalize dependency acceptance criteria, environment provisioning expectations, and a multi-asset reference bundle specification.
- Rationale: The initial T0 package named the required tools and references, but it did not yet distinguish clearly between FASTA, reference VCF/BCF, AF reference VCF/BCF, chain files, and indexing requirements.
- Validation impact: Transition to T1 remains blocked until dependency checks and reference bundle provisioning are completed and verified.
- Compatibility notes: The design keeps `CrossMap` as the preferred liftover component and continues to avoid `GWAS-VCF` / `gwas2vcf` in v1.
- Decision notes:
  - `GRCh37` remains canonical because v1 needs one internal source of truth and a stable basis for deriving the alternate build.
  - Both `GRCh37` and `GRCh38` outputs are required because downstream consumers may need either build, but internal logic should not split into two equal canonical paths.
  - `GWAS-VCF` / `gwas2vcf` remain excluded from v1 to avoid broadening scope and introducing a second core representation.
  - `CrossMap` remains preferred over the UCSC executable for portability and maintenance simplicity.
  - References are treated as a bundle rather than a single FASTA because rsID assignment, AF sanity checks, and liftover require distinct asset types.

## 2026-04-27

- Change: Added a staged validation design and the first implementation sequence toward T1.
- Rationale: The T0 package needed a clear separation between readiness verification, controlled validation, and realistic internal validation.
- Validation impact: The skill now distinguishes the roles of the public `GCST005038` example and the larger internal glaucoma file.
- Compatibility notes: The staged validation path keeps the skill narrow while still preparing for realistic workload conditions.
- Decision notes:
  - The public `GCST005038` file is the controlled first-check case.
  - The glaucoma summary-statistics file is the realistic stress and workflow-integrity case.

## 2026-04-27

- Change: Added first-step implementation scaffolding for environment readiness and reference-bundle verification.
- Rationale: The skill needed a concrete boundary before harmonization coding: a small readiness checker plus an explicit reference-bundle example file.
- Validation impact: Stage A readiness can now run against a specific checker entry point instead of design prose alone.
- Compatibility notes: The new scaffolding stays Python-first, file-based, and separate from the older exploratory harmonization code.
- Decision notes:
  - The active environment currently exposes `python3 3.12.4` and `pandas`, but it does not currently expose `gwaslab`, `yaml`, `pysam`, `pyfaidx`, or `CrossMap`.
  - The readiness checker should reuse only lightweight config and path patterns from the legacy scaffold, not the older harmonization logic itself.
  - A reference-bundle example file is useful now because the bundle remains unpinned, but the required metadata and path structure are already known.

## 2026-04-27

- Change: Added a real local reference-bundle draft for Stage A provisioning.
- Rationale: The generic example file was useful for schema definition, but readiness work now needs one concrete local bundle path convention and one file to fill in manually.
- Validation impact: The readiness checker can now be run against a realistic local bundle draft and report exact remaining failures.
- Compatibility notes: The draft remains intentionally unpinned and does not assume that reference assets already exist locally.
- Decision notes:
  - The working bundle root is set to `<COLLABORATOR_LEGACY_ROOT>/reference-bundles/gwas-harmonization`.
  - `MANUAL_FILL_REQUIRED` markers are used for all asset provenance fields that cannot be pinned yet.

## 2026-04-27

- Change: Provisioned a dedicated local Python 3.12 environment for Stage A and installed the required Python dependency stack plus `CrossMap`.
- Rationale: The readiness gate needed to move from design-time dependency planning to an actual runnable environment.
- Validation impact: Stage A software checks now pass in the dedicated environment; remaining failures are limited to missing reference-bundle assets and indexes.
- Compatibility notes: The environment is an x86_64 `venv` under the repository root and required a `polars` compatibility runtime for stable `gwaslab` import behavior.
- Decision notes:
  - Local Homebrew was detected at `<HOMEBREW_PREFIX>/bin/brew`, but it was not needed for this step.
  - Required packages now present in the dedicated environment: `gwaslab`, `pandas`, `PyYAML`, `pysam`, `pyfaidx`, `CrossMap`.
  - `CrossMap` required a separate successful install path after its `pyBigWig` dependency was built and installed.
  - Optional CLI tools `bcftools`, `bgzip`, and `tabix` remain unprovisioned by design at this stage.

## 2026-04-27

- Change: Audited the local filesystem for reusable reference assets and updated the bundle draft with the only clearly suitable local chain files.
- Rationale: Stage A reference failures should be reduced by reusing real local assets where they are unambiguous, while avoiding inappropriate substitution of study-specific files for general references.
- Validation impact: The readiness checker should no longer fail on the chain-file paths; remaining failures should be limited to FASTA, dbSNP, AF references, and their indexes.
- Compatibility notes: The reused chain files come from the installed `gwaslab` environment, so the bundle currently depends on that environment path remaining stable.
- Decision notes:
  - Reused local `hg19ToHg38.over.chain.gz` and `hg38ToHg19.over.chain.gz` from the `gwaslab` package installation.
  - Did not reuse local glaucoma `fixref.vcf.gz` files from `Downloads` because they are study-specific data products, not general dbSNP or AF reference assets.

## 2026-04-28

- Change: Triaged the local `reference` folder and refit the bundle draft around the usable local reference candidates.
- Rationale: The bundle needed to distinguish true v1-ready assets from helper-only files and from candidates that still require repair or replacement.
- Validation impact: The bundle now points directly to accepted local GRCh38 FASTA, both dbSNP VCF candidates, the GRCh37 AF VCF, and the chain files. Remaining readiness failures should now isolate the unresolved GRCh37 FASTA role, missing dbSNP indexes, and the missing GRCh38 AF primary entry.
- Compatibility notes: The bundle remains local-first and keeps unresolved roles explicit instead of forcing premature conversions.
- Decision notes:
  - `human_g1k_v37.fasta.gz` plus `.fai` was not accepted as the active GRCh37 FASTA entry because it does not currently work cleanly with the chosen Python reference-access path in its present compressed form.
  - `GRCh38_full_analysis_set_plus_decoy_hla.fa` plus `.fai` was accepted as the active GRCh38 FASTA candidate.
  - `GCF_000001405.25.gz` and `GCF_000001405.40.gz` were accepted as dbSNP VCF candidates pending index creation and downstream chromosome-style verification.
  - `ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz` was accepted as the active GRCh37 AF reference candidate.
  - The chromosome-split `1kGP_high_coverage_Illumina.chr*.vcf.gz` files were kept as helper or fallback resources, not as the primary GRCh38 AF entry for v1.
  - Duplicate files with suffixes such as `.1` were treated as redundant copies and not used in the bundle.
  - After the refit, Stage A reference failures were reduced to four unresolved areas: GRCh37 FASTA path, GRCh37 FASTA index, GRCh37 dbSNP index, GRCh38 dbSNP index, and the missing GRCh38 AF primary entry plus index.

## 2026-04-28

- Change: Resolved the local GRCh37 FASTA operational issue, verified dbSNP indexing, and accepted the chromosome-split GRCh38 AF files as the active v1 local strategy.
- Rationale: The remaining Stage A blockers were concrete file-preparation problems, not design ambiguity.
- Validation impact: The local bundle should now be able to pass Stage A fully under the current local-first readiness model.
- Compatibility notes: The GRCh38 AF role now relies on an explicit glob-based chromosome-split pattern, so the readiness checker was extended to validate file globs as bundle entries.
- Decision notes:
  - `human_g1k_v37.fasta.gz` was decompressed into the active local `human_g1k_v37.fasta` form and verified through the Python reference-access path.
  - The dbSNP `.tbi` files for both `GCF_000001405.25.gz` and `GCF_000001405.40.gz` are now present.
  - The split-per-chromosome GRCh38 AF strategy is accepted for v1 because all required chromosome VCFs and `.tbi` files are present locally and this is the simplest local-first path that avoids premature merging or workflow logic.
