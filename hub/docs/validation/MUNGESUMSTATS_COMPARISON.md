# MungeSumstats conventional baseline — Howard 2019

Date: 2026-10-07 (Australia/Brisbane). This comparison is descriptive: the two workflows use different reference representations and filtering policies, so a set difference is not evidence that either implementation is wrong.

## Inputs and environment

| Item | Value |
|---|---|
| Input | `Howard_2019_test.tab`, 10,000 unique rows |
| Input SHA256 | `ae0e96fa7fc0791b59e1f2dc46463ab56702b793ec11ff74f572d3ee6d386ad2` |
| Existing harmoniser H2 | 8,378 PASS rows; read only, not regenerated |
| H2 SHA256 | `423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d` |
| R / Bioconductor | R 4.3.2 / Bioconductor 3.18 |
| MungeSumstats | 1.10.1 |
| GRCh37 genome package | `BSgenome.Hsapiens.1000genomes.hs37d5` 0.99.1 |
| dbSNP package | `SNPlocs.Hsapiens.dbSNP155.GRCh37` 0.99.24 |
| Isolated-library footprint | 8,113,580 KiB (7.74 GiB) |

MungeSumstats was installed in an isolated worktree-local R library. Installation took 25 minutes and is reported as one-off setup, not per-run manual effort.

## Invocation and allele convention

The reproducible runner is [`scripts/baselines/run_mungesumstats_howard.R`](../../scripts/baselines/run_mungesumstats_howard.R). It supplies all 56 `format_sumstats` parameters explicitly. Generated outputs and logs are under `results/baselines/` and are gitignored.

The installed mapping maps names such as `EFFECT_ALLELE` to MSS `A2` and `OTHER_ALLELE` to MSS `A1`; run messages likewise say effect/frequency columns relate to A2. Howard uses input `A1` as effect and `A2` as other, so the explicit mapping was input `A1→MSS A2` and input `A2→MSS A1`; `FREQ→FRQ` was retained.

All parameters were the installed defaults except the required/reference settings, deterministic paths, forced execution, logging, and the two-row allele mapping:

| Parameter | Run (a) | Run (b) |
|---|---|---|
| `path` | Howard input path | same |
| `ref_genome` | `"GRCh37"` | same |
| `convert_ref_genome` | `NULL` | same |
| `chain_source` | `"ensembl"` | same |
| `convert_small_p` / `convert_large_p` / `convert_neg_p` | `TRUE / TRUE / TRUE` | same |
| `compute_z` / `force_new_z` | `FALSE / FALSE` | same |
| `compute_n` / `convert_n_int` | `0L / TRUE` | same |
| `impute_beta` / `es_is_beta` / `impute_se` | `FALSE / TRUE / FALSE` | same |
| `analysis_trait` / `ignore_multi_trait` | `NULL / FALSE` | same |
| `INFO_filter` / `FRQ_filter` | `0.9 / 0` | same |
| `pos_se` / `effect_columns_nonzero` | `TRUE / FALSE` | same |
| `N_std` / `N_dropNA` | `5 / TRUE` | same |
| `chr_style` / `rmv_chr` | `"Ensembl" / c("X","Y","MT")` | same |
| `on_ref_genome` / `infer_eff_direction` | `TRUE / TRUE` | same |
| `strand_ambig_filter` | `FALSE` | `TRUE` |
| `allele_flip_check` / `allele_flip_drop` | `TRUE / TRUE` | same |
| `allele_flip_z` / `allele_flip_frq` | `TRUE / TRUE` | same |
| `bi_allelic_filter` / `flip_frq_as_biallelic` | `TRUE / FALSE` | same |
| `snp_ids_are_rs_ids` / `remove_multi_rs_snp` | `TRUE / FALSE` | same |
| `frq_is_maf` | `TRUE` | same |
| `indels` / `drop_indels` | `TRUE / FALSE` | same |
| `dbSNP` | `155` | same |
| `check_dups` / `sort_coordinates` | `TRUE / TRUE` | same |
| `nThread` | `1L` | same |
| `save_path` | `howard_mss_strand_ambig_false.tsv` | `howard_mss_strand_ambig_true.tsv` |
| `write_vcf` / `tabix_index` | `FALSE / FALSE` | same |
| `return_data` / `return_format` | `FALSE / "data.table"` | same |
| `ldsc_format` / `save_format` | `FALSE / NULL` | same |
| `log_folder_ind` / `log_mungesumstats_msgs` | `TRUE / TRUE` | same |
| `log_folder` | run-specific ignored directory | run-specific ignored directory |
| `imputation_ind` / `force_new` | `FALSE / TRUE` | same |
| `mapping_file` | built-in mapping with exact A1/A2 targets swapped | same |
| `rmv_chrPrefix` | `NULL` | same |

Uncompressed TSV output was selected because the isolated source-built `data.table` lacked `fwrite` compression support. This changes storage, not row content.

## Complete row accounting

No run (c) was necessary: the Step 2 message logs and removed-row TSVs assign every input row exactly once. The comparison script asserts conservation and fails on overlaps, missing rows, unknown rows, or hash changes.

### MungeSumstats sequential dispositions

| MSS disposition | Run (a), keep ambiguous | Run (b), remove ambiguous |
|---|---:|---:|
| Unresolved or malformed rsID | 31 | 31 |
| Neither allele matches reference | 15 | 15 |
| Strand ambiguous | not filtered | 1,503 |
| Non-biallelic in dbSNP155 | 4,528 | 3,714 |
| PASS/output | 5,426 | 4,737 |
| Total | 10,000 | 10,000 |

The 31 unresolved/malformed rows and 15 allele-reference-mismatch rows are disjoint. Some MSS logs and outputs replace the input ID with a dbSNP155 rsID; the analysis preserves the MSS identifier but joins back to the original row by unique `(CHR, BP)`.

The large biallelic category is a reference-policy result. Installed MSS code classifies the dbSNP155 record's `alleles_as_ambig` IUPAC representation and retains codes representing fewer than three alleles. Thus a two-allele input row can be removed when its dbSNP155 rs record represents a multiallelic site. The harmoniser instead reported zero input-style multiallelic rows/loci in this dataset and did not apply this dbSNP-record-wide exclusion. These are different scopes, not evidence that one count is intrinsically correct.

### Why 1,503 strand rows reduce output by only 689

Run (a) shows what happened to the 1,503 rows later caught by run (b):

| Run (a) disposition of run (b)'s 1,503 ambiguous rows | Rows |
|---|---:|
| Passed run (a), therefore newly removed in run (b) | 689 |
| Already removed by run (a)'s later dbSNP155 biallelic filter | 814 |
| Total | 1,503 |

MSS applies the strand filter before the biallelic filter. In run (b), the 814 overlapping rows move from the later biallelic category into the earlier strand category: `4,528 - 814 = 3,714`. Only the 689 rows that passed run (a) reduce output: `5,426 - 689 = 4,737`.

### Harmoniser H1/H2 dispositions

| Disposition/review artifact | Rows |
|---|---:|
| H2 PASS | 8,378 |
| Strand ambiguous (non-exclusive) | 1,503 |
| dbSNP mismatch (non-exclusive) | 88 |
| dbSNP no match | 46 |
| REVIEW union | 1,622 |
| H1 total | 10,000 |

The review artifacts overlap: 15 rows are both dbSNP mismatch and strand ambiguous. The exclusive REVIEW combinations are 1,488 strand-only, 15 strand+dbSNP-mismatch, 73 dbSNP-mismatch-only, and 46 dbSNP-no-match.

## Variant-set comparison

| Set | Definition | Run (a) | Run (b) |
|---|---|---:|---:|
| Shared | H2 PASS and MSS PASS | 4,695 | 4,695 |
| Ours-only | H2 PASS, MSS removed | 3,683 | 3,683 |
| MSS-only | H2 REVIEW, MSS PASS | 731 | 42 |
| Neither | H2 REVIEW, MSS removed | 891 | 1,580 |
| Total | conserved input rows | 10,000 | 10,000 |

The shared count is identical because all 689 variants removed only by enabling the MSS strand filter are already REVIEW in H2.

### Reason cross-tab: run (a)

| Harmoniser disposition | MSS PASS | MSS malformed ID | MSS allele mismatch | MSS non-biallelic | Total |
|---|---:|---:|---:|---:|---:|
| PASS | 4,695 | 0 | 0 | 3,683 | 8,378 |
| dbSNP mismatch only | 42 | 0 | 0 | 31 | 73 |
| dbSNP mismatch + strand ambiguous | 6 | 0 | 0 | 9 | 15 |
| dbSNP no match | 0 | 31 | 15 | 0 | 46 |
| strand ambiguous only | 683 | 0 | 0 | 805 | 1,488 |
| Total | 5,426 | 31 | 15 | 4,528 | 10,000 |

### Reason cross-tab: run (b)

| Harmoniser disposition | MSS PASS | MSS malformed ID | MSS allele mismatch | MSS strand ambiguous | MSS non-biallelic | Total |
|---|---:|---:|---:|---:|---:|---:|
| PASS | 4,695 | 0 | 0 | 0 | 3,683 | 8,378 |
| dbSNP mismatch only | 42 | 0 | 0 | 0 | 31 | 73 |
| dbSNP mismatch + strand ambiguous | 0 | 0 | 0 | 15 | 0 | 15 |
| dbSNP no match | 0 | 31 | 15 | 0 | 0 | 46 |
| strand ambiguous only | 0 | 0 | 0 | 1,488 | 0 | 1,488 |
| Total | 4,737 | 31 | 15 | 1,503 | 3,714 | 10,000 |

The 3,683 ours-only rows are all MSS dbSNP155-record-level non-biallelic exclusions. Run (b)'s 42 MSS-only rows are harmoniser dbSNP-mismatch REVIEW rows that MSS retained after correcting their output identifiers. Run (a) additionally retains 689 H2 strand-review rows.

## Shared-variant field comparison

Both MSS runs share the same 4,695 H2 variants and have identical shared-field results.

| Check | Result |
|---|---|
| Effect/other labels | 4,695/4,695 exact after interpreting MSS A2 as effect and A1 as other |
| Absolute beta magnitude | 0 differences >1e-12; maximum `5.01e-14`, mean `1.07e-14` |
| P value | 4,695/4,695 exact; maximum absolute difference 0 |
| `N_CAS` / `N_CON` | 4,695/4,695 exact for each; 140 distinct case/control pairs retained |
| Documented-A2 beta sign | 15/4,695 agree; these 15 betas are zero; the other 4,680 are negated |
| Documented-A2 EAF, tolerance 1e-6 | 3/4,695 agree because FRQ=0.5; the other 4,692 are complements |
| Opposite-effect diagnostic reorientation | beta sign 4,695/4,695; EAF 4,695/4,695 within 1e-6, maximum EAF difference `6.62e-08` |

### Explanation of every shared disagreement

There is one systematic class, not thousands of independent disagreements. For every shared row, MSS values follow the allele-flip transform relative to H2/input:

- `MSS BETA = -H2 BETA` within numerical precision; 15 zero betas are invariant.
- `MSS FRQ = 1 - H2 EAF` within output precision; three values at 0.5 are invariant.
- Beta magnitude and p-value are unchanged.

Installed MSS code performs exactly that transform when its reference check flips a row: it swaps A1/A2, negates signed effect columns, and complements FRQ. However, after the explicit Howard-to-MSS mapping plus automatic direction inference/reference alignment, the written A2 labels equal H2's effect alleles for all shared rows while the written BETA/FRQ values carry the opposite-effect transform. Under the installed documentation's A2-effect interpretation, this is a semantic disagreement. If the MSS numeric fields are diagnostically reoriented from the opposite allele back to H2 A2, every beta sign and EAF agrees.

This report does not silently relabel MSS output or identify either tool as wrong. It records both the documented label convention and the observed value relationship, and preserves all 4,695 rows in the ignored disagreement TSVs.

### N handling

MSS was run with `compute_n=0L`. It retains per-variant `N_CAS` and `N_CON` but writes neither total `N` nor effective `NEFF`. H2 retains the same per-variant cases/controls and additionally computes `total_n = n_cases + n_controls` and case-control effective sample size `neff = 4*n_cases*n_controls/(n_cases+n_controls)`. Both formulas match on all 4,695 shared rows. MSS did not replace sample sizes with a study-wide constant.

## Findings

### Diagnostic run (c): `infer_eff_direction = FALSE`

Run (c) is a separate diagnostic with the same explicit parameters and allele mapping as run (a), including `strand_ambig_filter = FALSE`; only `infer_eff_direction` was changed from `TRUE` to `FALSE`. Runs (a) and (b) were not modified or regenerated. The diagnostic produced 5,426 data rows and the same output checksum as run (a) (`90c4f4d345a156055cefc1f9faae12be23563b1fd340d5a725b9f6cc3d011393`).

Among the 4,695 variants shared with H2, MSS A2 remained the documented effect allele and allele labels agreed for all rows. Under that A2-effect convention, only 15/4,695 beta signs agree (the 15 zero-beta rows); the other 4,680 beta values are sign-inverted. EAF agrees within `1e-6` for 3/4,695 rows (the frequency-0.5 invariants), while 4,692 are complements. Thus disabling effect-direction inference does not resolve the observed orientation relationship: the same uniform opposite-effect transform remains. Reorienting MSS to the opposite effect allele restores beta-sign agreement and EAF agreement within tolerance for all 4,695 shared rows.

## Outputs and checksums

| Artifact | Rows | SHA256 |
|---|---:|---|
| MSS run (a) TSV | 5,426 | `90c4f4d345a156055cefc1f9faae12be23563b1fd340d5a725b9f6cc3d011393` |
| MSS run (b) TSV | 4,737 | `1203da221e20c9cbf8ea4ddd3152f1ca20f13793420fc56faa3401c55a0f17b5` |
| H2 | 8,378 | `423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d` |

The ignored comparison artifacts are `comparison_summary.json`, complete `comparison_row_accounting.tsv`, run-specific reason cross-tabs, and run-specific shared-disagreement TSVs.

## Workflow effort

The figures separate one-off setup, per-run work, automated runtime, and post-run comparison. “Command batches” are timestamped operator invocations in the manual-effort log; a batch can contain multiple read-only shell checks.

| Workflow phase | Manual time | Command batches | Manual decisions | Automated runtime / outcome |
|---|---:|---:|---:|---|
| MSS isolated installation | 25 min one-off | 16 | 8 | Installation/download/compile; 7.74 GiB |
| MSS two-run configuration + verification | 2 min 42 s shared | 10 | 5 | (a) 137.519 s; (b) 154.398 s |
| MSS comparison and explanation | 7 min 19 s | 15 | 6 | comparison script <2 s per successful run |
| Our harmoniser | 0 min per supplied benchmark | 1 | 0 unless human review is requested | 71 s; 8,378 PASS + 1,622 REVIEW |

The harmoniser's REVIEW artifacts were produced automatically; no manual adjudication was performed here. If a downstream policy requires humans to resolve REVIEW rows, that separate effort is not included in the supplied 71-second/zero-decision benchmark.

## Reproduction

Run from this worktree with the isolated library already installed:

```bash
R_LIBS_USER="$PWD/results/baselines/mungesumstats-env/library" \
  Rscript --vanilla scripts/baselines/run_mungesumstats_howard.R

python3 scripts/baselines/compare_mungesumstats_howard.py
```

The comparison script verifies the pinned input and H2 SHA256 values before analysis.
