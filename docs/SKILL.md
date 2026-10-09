---
name: "GWAS Harmonization"
description: "Standardize and QC public human GWAS summary statistics using established tools and curated references."
status: "active"
validation_tier: "T2"
owner: "santiagod"
created: "2026-04-27"
last_updated: "2026-05-12"
interoperability:
  - "Python-first orchestration with reference files and CLI tools."
  - "Workflow logic should remain portable across agent backbones and manual shell execution."
backbone_notes:
  - "Primary implementation target is a local agent environment with shell access."
  - "Backbone-specific prompting or UI behavior should stay outside the core workflow."
---

# Purpose

Standardize and QC publicly available human GWAS summary statistics that arrive in heterogeneous tabular formats, using established tools and curated references rather than custom reimplementation of mature harmonization primitives.

v1 must produce outputs in both `GRCh37` and `GRCh38`. `GRCh37` is the canonical internal source of truth. `GRCh38` is always derived from the canonical harmonized result.

Naming note:
Use the durable capability name in Title Case inside this file. The containing skill folder should use the matching lowercase kebab-case slug.

The `name` field here should match the capability documentation `name` field and the registry `name` field exactly.

Every skill folder using this template is expected to include `SKILL.md`, `HISTORY.md`, and `VALIDATION.md`.

# Use When

- A public human GWAS summary-statistics file needs to be converted into a consistent internal schema.
- The source file has known or inferable genome build and enough variant information for reference-aware harmonization.
- You need auditable QC, harmonization decisions, and provenance-rich outputs for later downstream analysis.
- You want a Python-first workflow that orchestrates established tools and references rather than rebuilding them.

# Do Not Use When

- The task is downstream analysis such as LDSC, PRS, coloc, fine-mapping, or meta-analysis.
- The input is raw genotype data rather than summary statistics.
- The file mixes builds, species, or study designs in a way that cannot be cleanly separated first.
- The dataset is dominated by structural variants or complex indels that exceed the v1 SNP-focused scope.
- Required reference assets are unavailable and cannot be provisioned.

# Prerequisite Survey of Existing Tools/Packages

This section is mandatory before the skill can enter T0 Design.

Survey summary:

- `GWASLab`: preferred primary harmonization engine for v1 because it provides reference-dependent harmonization, rsID assignment, strand inference, and Python-first workflow support.
- `CrossMap`: preferred liftover engine for v1 because it is actively documented, scriptable, and avoids dependence on the UCSC executable.
- `bcftools`: accepted as an optional supporting normalization and reference utility, especially for spot checks and VCF-oriented normalization tasks.
- `MungeSumstats`: accepted as a comparator and benchmark implementation, but not the primary v1 path because v1 is Python-first.
- `GWAS-SSF` and `ss-validate`: optional compliance layer only, not core harmonization logic.
- `GWAS-VCF` and `gwas2vcf`: excluded from v1 to keep scope narrow and avoid a second file-format conversion system.

Why a new skill is still needed:

- Existing tools solve major primitives, but not the local orchestration policy: input triage, reference bundle selection, build policy, output contract, provenance logging, and reusable run discipline.
- Local scripts and external tools provide useful primitives, but the reusable value of this skill is the governed orchestration layer: readiness checks, bundle selection, build policy, QC policy, and provenance-rich outputs.

# Dependency Acceptance Framework

Every proposed dependency for this skill should be evaluated on:

- source provenance
- method relevance
- maintenance and operational credibility
- pipeline fit: scriptability, auditability, portability
- v1 decision: `core`, `optional`, `comparator/benchmark`, or `rejected`

Dependency acceptance table:

| Dependency | Source provenance | Method relevance | Maintenance / operational credibility | Pipeline fit | v1 decision |
| --- | --- | --- | --- | --- | --- |
| `GWASLab` | Publicly documented GWAS-specific harmonization package | Directly covers reference-aware harmonization, rsID assignment, strand inference, and allele flipping | Credible enough for primary use in v1 | Python-first, scriptable, auditable | `core` |
| `CrossMap` | Established assembly-conversion tool with maintained documentation | Directly fits `GRCh37 <-> GRCh38` conversion | Operationally credible and mature | CLI-friendly and easy to log | `core` |
| `bcftools` | Standard htslib ecosystem tool | Useful for normalization, REF checks, and VCF-oriented spot checks | Very high operational credibility | Excellent shell interoperability | `optional` |
| `MungeSumstats` | Published Bioconductor package for GWAS summary-stat standardization and QC | Strong comparator and benchmark path | High credibility via Bioconductor | Good auditability, but R-first | `comparator/benchmark` |
| `GWAS-SSF` / `ss-validate` | Tied to GWAS Catalog-style standards work | Useful for optional compliance checks only | Acceptable if pinned and maintained | Suitable as terminal validation, not harmonization core | `optional` |
| `GWAS-VCF` / `gwas2vcf` | Strong external ecosystem | Not needed for narrow v1 scope | Credible, but outside chosen scope | Would add a second core representation system | `rejected` |

Primary engine note for `GWASLab`:

- Official source and docs should be treated as the authority for supported harmonization behavior.
- It is acceptable as the primary v1 engine because it already covers the mature reference-aware primitives this skill needs while fitting the Python-first implementation path.
- Remaining cautions: exact package version still needs to be pinned, behavior still needs to be validated on the controlled and realistic local examples, and policy decisions for unresolved alleles, missing `SE`, and build ambiguity still belong to the skill layer rather than the package alone.

# Environment Requirements

This section is mandatory before the skill can enter T0 Design.

## Environment Provisioning

Required runtime:

- Python 3.11+ or 3.12

Required Python packages:

- `GWASLab`
- `CrossMap`
- `pandas`
- `PyYAML`
- `pysam`
- `pyfaidx` or the equivalent reference-access dependency required by the chosen implementation path

Optional CLI support tools:

- `bcftools`
- `bgzip`
- `tabix`

Recommended local development installation approach:

1. Create one dedicated Python 3.12 environment with either `python -m venv` or `micromamba`.
2. Install the required Python stack first:
   - `GWASLab`
   - `CrossMap`
   - `pandas`
   - `PyYAML`
   - `pysam`
   - `pyfaidx`
3. Install optional CLI tools separately only when the selected run profile needs them.
4. Record the exact install commands and pinned versions in validation notes once the first working environment exists.

Installation expectations:

- The skill should document a reproducible installation path for the accepted Python stack.
- Missing required dependencies should fail fast with explicit guidance.
- Optional CLI tools should be verified explicitly when the selected run profile depends on them.

Verification checks expected before T1:

- Python version check
- import checks for `gwaslab`, `pandas`, `yaml`, `pysam`, `pyfaidx`
- CLI check for `CrossMap`
- CLI checks for `bcftools`, `bgzip`, and `tabix` when required by the chosen profile
- output directory writability check for the planned run location
- reference-bundle metadata file presence and parseability check

## Reference Bundle Specification

The reference requirement for this skill is a bundle. FASTA is only one component.

### FASTA assets

- `GRCh37` FASTA
- `GRCh38` FASTA

Use:

- direct reference-sequence checks
- any step requiring lookup of the reference base

Indexes:

- FASTA index files where required by the implementation or underlying libraries

### Reference variant assets

- dbSNP VCF/BCF for `GRCh37`
- dbSNP VCF/BCF for `GRCh38`

Use:

- rsID assignment
- variant-aware harmonization support

Indexes:

- bgzip/tabix or BCF indexing as required by the toolchain

### Allele-frequency reference assets

- AF reference VCF/BCF for `GRCh37`
- AF reference VCF/BCF for `GRCh38`

Use:

- strand inference support
- allele-frequency sanity checks

Indexes:

- bgzip/tabix or BCF indexing as required by the toolchain

### Liftover assets

- `GRCh37 -> GRCh38` chain file
- `GRCh38 -> GRCh37` chain file

Use:

- coordinate conversion with `CrossMap`
- generation of the derived non-canonical build outputs

### Reference metadata requirements

Every bundle component should be documented with:

- source
- build
- version or release
- chromosome naming style
- provenance notes sufficient to reproduce retrieval

### Workflow linkage

- FASTA is required for reference-sequence checks.
- Reference VCF/BCF is required for rsID assignment and variant-aware matching.
- AF VCF/BCF is required for strand inference and AF sanity checks.
- Chain files are required for `GRCh37 <-> GRCh38` conversion through `CrossMap`.

Required reference bundle assets:

- `GRCh37` FASTA plus required index
- `GRCh38` FASTA plus required index
- dbSNP VCF/BCF for `GRCh37` plus required index
- dbSNP VCF/BCF for `GRCh38` plus required index
- AF reference VCF/BCF for `GRCh37` plus required index
- AF reference VCF/BCF for `GRCh38` plus required index
- `GRCh37 -> GRCh38` chain file
- `GRCh38 -> GRCh37` chain file

Recommended local reference root layout:

```text
<reference-root>/
  metadata/
    reference-bundle.yaml
  grch37/
    fasta/
      genome.fa
      genome.fa.fai
    dbsnp/
      dbsnp.vcf.gz
      dbsnp.vcf.gz.tbi
    af/
      af_reference.vcf.gz
      af_reference.vcf.gz.tbi
  grch38/
    fasta/
      genome.fa
      genome.fa.fai
    dbsnp/
      dbsnp.vcf.gz
      dbsnp.vcf.gz.tbi
    af/
      af_reference.vcf.gz
      af_reference.vcf.gz.tbi
  chains/
    GRCh37_to_GRCh38.chain.gz
    GRCh38_to_GRCh37.chain.gz
```

Reference-bundle metadata should include at minimum:

- `bundle_name`
- `bundle_version`
- `bundle_root`
- `maintainer`
- `notes`
- per-asset `path`
- per-asset `source`
- per-asset `build`
- per-asset `version`
- per-asset `chromosome_style`
- per-asset `index_path` where applicable

Still unpinned in the current local bundle:

- exact `GRCh37` FASTA source and release
- exact `GRCh38` FASTA source and release
- exact dbSNP releases for both builds
- exact AF reference source and release for both builds
- exact chain-file provenance if more than one acceptable source exists

Current operational environment status:

- The dedicated local environment `.venv-gwas-harmonization` is provisioned and usable for the current skill path.
- The current local reference bundle resolves under the readiness checker, including FASTA, dbSNP, AF, and chain-file paths.
- Required Python imports used by the current local runner are operational in that environment: `gwaslab`, `pandas`, `yaml`, `pysam`, and `pyfaidx`.
- `CrossMap` is available in the dedicated environment for profiles that require it.
- Optional CLI tools `bcftools`, `bgzip`, and `tabix` remain profile-dependent rather than baseline requirements for the validated local runner.

# Inputs

- One public human GWAS summary-statistics file in TSV, TXT, CSV, or gzip-compressed tabular form.
- Declared or strongly inferable source build: `GRCh37` or `GRCh38`.
- Required minimum variant fields:
  - chromosome
  - position
  - effect allele
  - other allele
  - p-value
- At least one usable effect representation:
  - `beta` and optionally `se`, or
  - `odds_ratio` with enough information to derive `beta` and ideally `se`
- Study-level metadata:
  - phenotype name
  - study type
  - build
  - source file identifier

Acceptable input variations:

- Heterogeneous column names resolved through explicit mapping.
- Missing `rsid` if coordinate and allele-based reference lookup is possible.
- Missing `se` when derivable from confidence intervals.
- Input on either `GRCh37` or `GRCh38`, provided the build is explicit or resolvable.

# Outputs

- Canonical `GRCh37` harmonized table in `TSV.GZ`
- Derived `GRCh38` harmonized table in `TSV.GZ`
- Canonical `GRCh37` filtered pass table in `TSV.GZ`
- Derived `GRCh38` filtered pass table in `TSV.GZ`
- Metadata sidecar in `YAML`
- Structured QC metrics
- Review tables for explicit v1 review buckets
- Run log / provenance record
- Optional standards-compliance validation report when invoked

Canonical v1 design choices:

- Canonical internal build: `GRCh37`
- Required derived output build: `GRCh38`
- Canonical internal table format: gzipped TSV plus YAML sidecar

# Current Validation State

- Current lifecycle status: `active`
- Current validation tier: `T2`
- Practical stage: `T2 Internal Validation`
- Validation activity status: `on hold as of 2026-05-12`
- Current implementation boundary:
  - local readiness gate
  - canonical `GRCh37` harmonization path
  - canonical `GRCh37` dbSNP-aware annotation and explicit v1 dbSNP policy
  - derived `GRCh38` output
  - pre-reporting QC/review tables and report-ready metadata
  - report-statistics/static-plot helper
  - final static HTML report assembly

Current validation evidence includes:

- controlled public example execution
- realistic local `50k` subset validation
- targeted dbSNP backfill micro-test
- realistic `50k` subset-scale dbSNP backfill validation
- realistic end-to-end local run on a filtered real-data input with final HTML report output

Still not yet validated at full scale:

- full realistic local file with the current dbSNP-enabled path active
- cross-environment or external `T3` validation

Hold decision:

- Further local validation is paused because the laptop is resource-constrained for the remaining full-scale work.
- The next development focus is a new skill that converts existing skills into PBS-ready HPC pipelines.
- The intended architecture keeps Codex as the local planner/code agent and adds an MCP bridge for controlled HPC inspection, staging, PBS submission, monitoring, log retrieval, and result synchronization.
- Existing T2 evidence remains valid for the documented local implementation boundary, but no new validation promotion should be claimed until the HPC pipeline path is designed and tested.

# Workflow

1. Input triage
   - Verify file type, compression, row/column shape, declared study metadata, and source build.
   - Skill logic owns acceptance checks and run-policy decisions.
2. Format normalization
   - Resolve heterogeneous headers into the canonical schema and coerce basic types.
   - Reuse local mapping and normalization logic where justified, but remove interactive-only behavior.
3. Build handling
   - Convert all accepted inputs into canonical `GRCh37` representation.
   - Current local implementation derives `GRCh38` from the canonical result with `GWASLab.liftover()`, while `CrossMap` remains an accepted core dependency for direct build-conversion paths if needed later.
   - Generate `GRCh38` only from the canonical `GRCh37` harmonized result.
4. Reference-based harmonization
   - Use GWASLab as the primary engine to check reference alignment, assign rsIDs where possible, infer strand where needed, and flip allele-specific statistics when justified.
5. QC and filtering
   - Apply explicit row-level QC after harmonization.
   - Core v1 checks cover required fields, p-value bounds, coordinate validity, allele validity, duplicates, strand-ambiguity policy, and basic effect-stat sanity.
   - Exact duplicate rows and multiallelic-style rows are summarized and emitted in review tables by default rather than being removed solely for review purposes.
   - Allele/strand-ambiguous rows are retained by default when otherwise valid, but they remain explicitly flagged and reviewable.
6. Optional standards validation
   - Optionally validate final output against a GWAS-SSF or GWAS Catalog-style convention when that compatibility is needed.
7. Output generation
   - Emit canonical `GRCh37` harmonized output first.
   - Emit derived `GRCh38` harmonized output from the canonical representation.
   - Emit corresponding filtered outputs and shared provenance artifacts.
8. Provenance and logging
   - Record mapping choices, build decisions, references used, exact captured runtime and package versions where available, dropped/flagged rows, and unresolved issues.

# Standard Local Usage Pattern

The standard v1 local usage pattern is a three-step artifact-producing path built on the canonical `GRCh37` filtered output.

## Required standard inputs

- one mapped GWAS summary-statistics input file
- one explicit column-mapping YAML
- one study-config YAML with study metadata
- one local reference-bundle YAML
- one fresh output root for the run

## Standard command path

1. Readiness gate
   - helper: `scripts/readiness_check.py`
   - purpose: confirm environment imports, optional CLI presence, bundle parseability, reference assets, indexes, and output writability before running harmonization
2. Harmonization run
   - helper: `scripts/run_canonical_grch37.py`
   - purpose: normalize input, harmonize canonically on `GRCh37`, apply dbSNP annotation/policy, emit derived `GRCh38`, write review tables, metadata, QC artifacts, and run log
3. Report-prep artifacts
   - helper: `scripts/generate_report_stats_plots.py`
   - purpose: consume the canonical `GRCh37` filtered output plus metadata YAML and emit report-ready statistics plus static plot files
4. Final HTML report assembly
   - helper: `scripts/assemble_html_report.py`
   - purpose: consume `report_stats.json`, metadata YAML, review-table metadata, and static figures and assemble one static HTML report

## Standard execution pattern

Readiness:

```bash
.venv-gwas-harmonization/bin/python .agents/skills/gwas-harmonization/scripts/readiness_check.py \
  --reference-bundle .agents/skills/gwas-harmonization/references/reference-bundle.local.yaml \
  --output-dir <fresh-output-root>
```

Harmonization:

```bash
.venv-gwas-harmonization/bin/python .agents/skills/gwas-harmonization/scripts/run_canonical_grch37.py \
  --input <input.tsv.gz> \
  --mapping <mapping.yaml> \
  --study-config .agents/skills/gwas-harmonization/local_glaucoma_mtag_study.runtime.yaml \
  --reference-bundle .agents/skills/gwas-harmonization/references/reference-bundle.local.yaml \
  --outdir <fresh-output-root> \
  --output-prefix <run-prefix>-canonical-grch37
```

Report statistics and plots:

```bash
.venv-gwas-harmonization/bin/python .agents/skills/gwas-harmonization/scripts/generate_report_stats_plots.py \
  --filtered-tsv <fresh-output-root>/<run-prefix>-canonical-grch37.filtered.tsv.gz \
  --metadata-yaml <fresh-output-root>/<run-prefix>-canonical-grch37.metadata.yaml
```

HTML report assembly:

```bash
.venv-gwas-harmonization/bin/python .agents/skills/gwas-harmonization/scripts/assemble_html_report.py \
  --report-stats-json <fresh-output-root>/<run-prefix>-canonical-grch37.report_stats.json \
  --metadata-yaml <fresh-output-root>/<run-prefix>-canonical-grch37.metadata.yaml
```

## Canonical versus derived outputs

- Canonical output build: `GRCh37`
- Derived output build: `GRCh38`
- Reporting dataset: canonical `GRCh37` filtered output only
- Derived `GRCh38` artifacts remain part of the run contract and provenance record, but they are not the basis for v1 statistics or the HTML report

## Standard artifact contract

Normal successful runs now emit:

- canonical `GRCh37` harmonized `TSV.GZ`
- canonical `GRCh37` filtered `TSV.GZ`
- derived `GRCh38` harmonized `TSV.GZ`
- derived `GRCh38` filtered `TSV.GZ`
- run metadata `YAML`
- QC metrics `JSON`
- QC steps `TSV`
- run log
- review tables for the current v1 review buckets
- report-statistics summary `JSON`
- static plot files:
  - `QQ`
  - `Manhattan`
  - effect-size distribution
  - effect-allele-frequency distribution
  - p-value distribution
- final static HTML report

## What a normal successful run looks like

- readiness gate passes with the chosen reference bundle and output root
- harmonization completes without fatal dependency or reference failures
- canonical `GRCh37` filtered output exists and is non-empty unless QC legitimately removes all rows
- derived `GRCh38` outputs exist and record any unmapped rows explicitly
- metadata captures row accounting, build assumptions, tool names, exact captured runtime/package versions, review-bucket counts, and report semantics
- `report_stats.json` and static figures are produced from the canonical filtered output
- one final HTML report exists and its artifact appendix points back to this run's emitted artifacts

# First T1 Implementation Sequence

Build order for the first T1 implementation:

1. Environment/readiness module
   - Implement fail-fast checks for Python packages, CLI tools, reference bundle paths, and required indexes before any GWAS file is processed.
2. Reference bundle configuration layer
   - Implement one explicit configuration object or file describing FASTA, dbSNP, AF references, chain files, indexes, and associated metadata.
3. Input triage and mapping layer
   - Reuse and refactor the local mapping and normalization logic from the legacy Python scaffold where justified.
   - Remove interactive behaviors and dataset-specific assumptions.
4. Canonical `GRCh37` harmonization path
   - Delegate reference-aware harmonization to `GWASLab`.
   - Keep orchestration, policies, metadata capture, and output contract in the skill logic.
5. Derived `GRCh38` output path
   - Implement derived `GRCh38` output from the canonical `GRCh37` result.
   - The current local runner uses `GWASLab.liftover()` with the bundle-configured chain file.
6. QC / filtering outputs
   - Reuse and refine the local QC logic where justified, but only after reference-based harmonization is in place.
7. Validation execution
   - Run the controlled public example first.
   - Run the larger realistic internal validation case second.

Local legacy code reuse plan:

- Candidate for reuse/refactor:
  - mapping resolution logic from the local pipeline scaffold
  - basic tabular normalization logic
  - QC reporting / metrics pattern
- Do not treat as already skill-ready:
  - interactive mapping behavior
  - ad hoc study configs with unknown build placeholders
  - any custom harmonization logic that should instead be delegated to `GWASLab`

Replace with external tools instead of reimplementing:

- reference-based allele alignment
- strand inference support
- rsID assignment support
- build liftover

# Current v1 QC And Review Contract

Current implemented v1 handling:

- Canonical build: `GRCh37`
- Derived build: `GRCh38`
- Primary effect field for report-ready use: `beta`
- Effect rule: use mapped `beta` when present; otherwise derive `beta = log(odds_ratio)` when `odds_ratio` is available and valid
- Primary frequency field for report-ready use: `effect_allele_frequency`
- Frequency rule: interpret the active frequency field as effect-allele frequency aligned to `effect_allele`
- Report-facing chromosome field: `report_chr`
- Supported report-facing chromosome values: `1..22`, `X`, `Y`, `MT`
- Chromosome normalization rule: strip an optional `chr` prefix, uppercase sex chromosomes, and normalize `M` to `MT`

Current review-bucket detection and retention rules:

- `dbsnp_mismatch`
  - Inclusion rule: `dbsnp_rsid_match_status == mismatch`
  - Harmonized output: retain
  - Filtered output: exclude
- `dbsnp_no_match`
  - Inclusion rule: `dbsnp_rsid_match_status == no_match`
  - Harmonized output: retain
  - Filtered output: exclude
- `derived_liftover_unmapped`
  - Inclusion rule: `gwaslab_status_after_liftover == UNMAPPED_LIFTOVER`
  - Harmonized output: retain
  - Filtered output: exclude
- `duplicate_variant`
  - Detection rule: exact duplicate `report_variant_key` values where `report_variant_key = report_chr:pos:effect_allele:other_allele`
  - Harmonized output: retain
  - Filtered output: retain if no other QC failure applies
- `multiallelic_style`
  - Detection rule: rows flagged `qc_non_biallelic` or loci with more than one distinct allele pair at the same `report_locus_key`
  - Harmonized output: retain
  - Filtered output: retain if no other QC failure applies
- `strand_ambiguous`
  - Detection rule: allele pairs `A/T`, `T/A`, `C/G`, or `G/C`
  - Harmonized output: retain
  - Filtered output: retain if no other QC failure applies

Current review-table outputs:

- canonical `dbsnp_mismatch`
- canonical `dbsnp_no_match`
- canonical `duplicate_variant`
- canonical `multiallelic_style`
- canonical `strand_ambiguous`
- derived `liftover_unmapped`

Current report-ready metadata contract:

- run metadata
- runtime environment with exact captured Python and package versions for the active harmonization path
- input path and size
- study context when available
- source build status: declared plus explicit assumption when needed
- canonical versus derived row accounting
- missingness and numeric sanity summaries through QC metrics
- dbSNP summary counts
- duplicate summary
- multiallelic-style summary
- strand-ambiguity summary
- derived unmapped summary
- effect semantics statement
- frequency semantics statement
- top-hit snapshot
- future plot contract for `qq_plot`, `lambda_gc`, `manhattan_plot`, `effect_size_distribution`, and `frequency_distribution`

Current report-prep helper outputs:

- skill-local helper: `scripts/generate_report_stats_plots.py`
- input boundary: canonical `GRCh37` filtered output plus metadata YAML from the validated workflow artifacts
- static plot outputs:
  - `QQ` plot
  - `Manhattan` plot
  - effect-size distribution
  - effect-allele-frequency distribution
  - p-value distribution
- machine-readable report-stats summary in `JSON`
- exact captured Python and package versions for the report-statistics helper plus the upstream harmonization runtime block
- exact `lambda_gc` implementation uses `scipy.stats.chi2.isf()` and `scipy.stats.chi2.ppf()` rather than hard-coded chi-square constants

Current HTML report assembly outputs:

- skill-local helper: `scripts/assemble_html_report.py`
- input boundary: existing `report_stats.json`, metadata YAML, review-table metadata, and static plot PNGs from the validated artifact root
- output: one static HTML report with inline CSS and relative image links
- package model: existing Python standard library plus `pandas` and `PyYAML`; no extra templating package is required for v1
- version provenance: when captured in emitted artifacts, the report renders exact Python and package versions for harmonization, report statistics, and HTML assembly

Minimum success criteria for `T1 Built`:

- Canonical `GRCh37` harmonization path works end to end on the controlled example.
- Derived `GRCh38` output path works from the canonical result.
- Metadata, QC outputs, and run provenance are emitted deterministically.
- Dependency and reference bundle checks fail fast and clearly when prerequisites are missing.

# Readiness Module Plan

Implement the readiness gate before the harmonization path.

First implementation boundary:

- a lightweight readiness checker script under this skill folder
- one reference-bundle example configuration file under this skill folder

The readiness checker should:

- verify Python version
- verify required Python-package imports
- verify required CLI tool presence
- verify optional CLI tool presence when explicitly requested
- parse the reference-bundle metadata file
- verify required reference asset paths
- verify required index paths
- verify output directory writability
- exit nonzero when any readiness category fails after printing a concise summary

Suggested inputs:

- `--reference-bundle <path>`
- `--output-dir <path>`
- repeated `--require-cli <tool>` for optional CLI tools that become required under the selected run profile

Suggested outputs:

- terminal pass/fail summary
- optional JSON summary file in a later implementation pass if artifact writing becomes useful

Reuse and implementation guidance:

- reuse the lightweight YAML/JSON config-loading pattern from the local `gwas_pipeline/config.py` scaffold
- reuse deterministic path-handling ideas from the local `gwas_pipeline/schema.py` and `gwas_pipeline/utils.py` scaffold
- implement dependency checks and reference-bundle validation as new logic for this skill rather than repurposing the old harmonization CLI

# Validation Example

Controlled validation example:

- Use the local public GWAS example file [gcst005038_example.tsv](<COLLABORATOR_LEGACY_ROOT>/scripts/gcst005038_example.tsv).
- Goal: confirm that the workflow can normalize a small public file into the canonical schema, preserve provenance, and surface expected limitations clearly.
- Expected design-time limitation: this example lacks standard errors, so harmonized output should succeed while filtered pass output may exclude rows under the default QC policy.

Realistic internal validation example:

- Use the larger internal file [out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.txt.gz](<COLLABORATOR_LEGACY_ROOT>/scripts/out_EUR_glaucoma_VCDR_IOP_group_Z_scaleN_update_CLSA_trait_1.txt.gz).
- Goal: stress the workflow on a realistically sized heterogeneous GWAS file and evaluate path robustness, throughput, metadata handling, and failure reporting.
- Current operational note: the source materials still leave the declared build unknown, so local runs record an explicit `GRCh37` assumption for the reference-check step and should keep that provenance visible.

# Known Limitations

- v1 is intentionally limited to public human GWAS summary statistics.
- v1 is SNP-first; complex indels and structural variants are out of scope for the reliable path.
- Build must be known or strongly inferable; mixed-build inputs are out of scope.
- No GWAS-VCF path in v1.
- Optional standards validation is not the core harmonization engine.
- The current validated local runs still depend on explicit `GRCh37` source-build assumptions when input study materials do not declare the build.
- The current local bundle is operational but still partly unpinned in its provenance metadata.
- The current full-scale completed local runs do not yet cover the dbSNP-enabled path on the full realistic input.
- The first static plot/statistics helper is implemented.
- The first HTML report assembly layer is implemented for the validated local artifact path.
- A richer multi-run or cross-dataset reporting layer is still out of scope for v1.

# Provenance And Validation Expectations

- The repository files and emitted artifacts remain the operational source of truth.
- Every behavior-changing workflow update should be reflected in `HISTORY.md`.
- Every meaningful run that changes confidence in the skill should be captured in `VALIDATION.md`.
- Report outputs should always be traceable back to one explicit artifact root and one explicit canonical filtered `GRCh37` input.
- Build assumptions, unresolved parser warnings, unpinned bundle provenance, and review-bucket counts should remain explicit rather than hidden behind a success summary.

# Next Likely Improvements

- design and build an HPC pipeline-conversion skill for turning existing skills into PBS-ready workflows
- define a secure MCP bridge architecture for controlled SSH/PBS interaction with the HPC system
- resume full-scale GWAS harmonization validation on HPC after the pipeline-conversion path is ready
- decide whether the very large Manhattan `SVG` companion should be retained as-is, simplified, or made optional
- keep optional multi-run reporting and external `T3` validation out of scope until the current local path is stable enough to justify them

# Validation History Summary

Current state: `T2 Internal Validation`, with further validation activity on hold as of 2026-05-12.

The skill has moved beyond design and first build. The repository now contains an operational readiness gate, a working canonical-`GRCh37` plus derived-`GRCh38` local runner, completed controlled and realistic subset validations, executable dbSNP policy validation, explicit review-table emission, a defined pre-reporting metadata contract, a static report-statistics/plots helper over the canonical filtered artifacts, and a final HTML report assembly layer for the validated local artifact path. Completed full-file local artifacts currently cover the non-dbSNP path. Detailed validation rounds, caveats, and remaining gaps are recorded in `VALIDATION.md`.

# Related Capabilities

- Potential complement: dependency readiness assessment
- Potential complement: validation record review
- Potential complement: cross-environment comparison

# Interoperability Notes

- The workflow should remain portable across Codex-like and Claude-like backbones because the core logic is file-based and shell-oriented.
- The primary implementation path is Python-first, but the design remains comparable to R-based alternatives such as `MungeSumstats`.
- Tool-specific behavior should be documented explicitly so that a future non-Python implementation can be compared or substituted.

# References

- GWASLab harmonization docs: https://cloufield.github.io/gwaslab/Harmonization/
- GWASLab overview: https://cloufield.github.io/gwaslab/
- MungeSumstats package page: https://bioconductor.org/packages/MungeSumstats
- CrossMap docs: https://crossmap.readthedocs.io/
- bcftools manual: https://www.htslib.org/doc/1.12/bcftools.html
- GWAS-SSF repository: https://github.com/EBISPOT/gwas-summary-statistics-standard
- GWAS Catalog summary statistics page: https://www.ebi.ac.uk/gwas/downloads/summary-statistics
- `ss-validate`: https://pypi.org/project/ss-validate/
