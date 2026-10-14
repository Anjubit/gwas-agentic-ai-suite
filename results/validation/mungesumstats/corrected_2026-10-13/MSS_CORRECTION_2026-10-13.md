# MungeSumstats baseline correction (2026-10-13)

The original runs (a) and (b), their logs, the comparison outputs in `results/baselines/` and
`docs/validation/MUNGESUMSTATS_COMPARISON.md` were **not edited or deleted**. All new files are in
this folder.

## Cause

`scripts/baselines/run_mungesumstats_howard.R` (lines 28–30) tried to swap the meaning of the Howard
allele columns by editing MungeSumstats' own mapping table:

```r
mapping_file$Corrected[mapping_file$Uncorrected == "A1"] <- "A2"
mapping_file$Corrected[mapping_file$Uncorrected == "A2"] <- "A1"
```

MungeSumstats 1.10.1 skips a rename when the target column name already exists. Source:
`MungeSumstats:::standardise_sumstats_column_headers_crossplatform`, deparsed line 17 of the
installed package:

```r
if (un %in% column_headers & (!cr %in% column_headers)) {
    data.table::setnames(sumstats_dt, un, cr)
}
```

The input already contains both `A1` and `A2`, so both renames (A1→A2 and A2→A1) were skipped
without any message. Input `A1` stayed MSS `A1`, which MSS treats as the non-effect allele.
Input `A2` stayed MSS `A2`, which MSS treats as the effect allele. MSS therefore read Howard's
BETA and FREQ as referring to input A2.

Two-step renaming through intermediate names in the mapping table (A1→EFF_TMP→A2) cannot fix
this. The same function reads the column names once (line 10, `column_headers <- names(sumstats_dt)`)
before its rename loop, so the second step never sees `EFF_TMP`. The fix therefore renames the
columns in a copy of the input instead.

## Evidence

1. **Flip counts.** MSS flips (swaps alleles and negates BETA, complements FRQ) every row whose
   MSS `A1` is not the GRCh37 reference base.
   - Original run (a) log: "There are **5,282** SNPs where A1 doesn't match the reference genome."
   - GRCh37 FASTA check of all 10,000 input rows: input A2 is the reference base in **5,282** rows,
     input A1 in **4,672**, and neither in 46.
   - So MSS A1 was input A1 (it flipped the rows where input A1 is not the reference). With the
     intended mapping it would have flipped the 4,672 rows where input A1 is the reference.
   - Corrected runs, log line 44: "There are **4,672** SNPs where A1 doesn't match the reference
     genome."
2. **Howard ReadMe** (Edinburgh DataShare, doi 10.7488/ds/2458 → handle 10283/3203, `ReadMe.txt`),
   verbatim:
   > A1 - Effect allelle
   > A2 - Alternative allele
   > Freq - Frequency of A1 allele
   > LogOR - Log odds ratio for A1 allele
3. **Not caused by direction inference.** The original diagnostic run (c) with
   `infer_eff_direction = FALSE` produced output byte-identical to run (a).
4. **The framework's convention matches the ReadMe.** `configs/run_configs/howard2019/mapping.yaml`
   maps `effect_allele: A1`, `other_allele: A2`.

## Fix

- `howard_input_header_renamed.tab` is a copy of the input with **only the header changed**:
  `A1` → `EFFECT_ALLELE`, `A2` → `OTHER_ALLELE`. The data rows are byte-identical to the original.
  - Copy SHA256: `d53170d978c5d669f72725c761fd34e475ef9c671ae7948bf848659cfba6f0b5`.
  - Original input: `ae0e96fa…6ad2`.
- The installed default mapping sends `EFFECT_ALLELE` → `A2` and `OTHER_ALLELE` → `A1`. No custom
  mapping edit is needed, and the runner asserts both.
- `run_mungesumstats_howard_fixed.R` is the original runner with the same 56 explicit parameters.
  Only the input path, the output folder and the mapping block changed.
- Runs:
  - **c-fixed**: `strand_ambig_filter = FALSE`, 107.363 s.
  - **d-fixed**: `strand_ambig_filter = TRUE`, 61.682 s.
- The comparison script `scripts/baselines/compare_mungesumstats_howard.py` was run unmodified with
  `--baseline-dir results/baselines/corrected_2026-10-13`. Symlinks give it the file names it expects:
  `howard_mss_strand_ambig_false*` → c-fixed and `howard_mss_strand_ambig_true*` → d-fixed. Its
  "run a" and "run b" therefore mean c-fixed and d-fixed.

## Old vs new results (shared variants with framework H2 = 4,695 in every run)

| | Run (a) original | c-fixed | Run (b) original | d-fixed |
|---|---|---|---|---|
| MSS PASS rows | 5,426 | 5,426 | 4,737 | 4,737 |
| Removed: non-biallelic (dbSNP155) | 4,528 | 4,528 | 3,714 | 3,714 |
| Removed: strand-ambiguous | — | — | 1,503 | 1,503 |
| Removed: allele ≠ reference / malformed rsID | 15 / 31 | 15 / 31 | 15 / 31 | 15 / 31 |
| Rows flipped by MSS | 5,282 | **4,672** | 5,282 | **4,672** |
| Shared / ours-only / MSS-only / neither | 4,695 / 3,683 / 731 / 891 | same | 4,695 / 3,683 / 42 / 1,580 | same |
| Effect-allele labels agree | 4,695 | 4,695 | 4,695 | 4,695 |
| Beta sign agrees (MSS A2 = effect) | 15 (zero betas only) | **4,695** (4,680 same + 15 zero) | 15 | **4,695** |
| FRQ = framework EAF within 1e-6 | 3 | **4,695** (max diff 6.62e-8) | 3 | **4,695** |
| Max abs beta magnitude difference | 5.01e-14 | 5.01e-14 | 5.01e-14 | 5.01e-14 |
| Max p difference | 0 | 0 | 0 | 0 |
| N_CAS / N_CON agree | 4,695 / 4,695 | 4,695 / 4,695 | 4,695 / 4,695 | 4,695 / 4,695 |
| Output SHA256 | `90c4f4d3…1393` | `eb70651a…51a1` | `1203da22…7b5` | `7ac5a51a…7d8d` |

Row dispositions do not depend on allele orientation and are unchanged. Only the sign of BETA and
the orientation of FRQ changed. With the corrected mapping, the two tools agree on every shared
variant: betas lie on y = x. The comparison wrote 0 disagreement rows for either corrected run.

## Caveat: provenance of the Howard extract

The local extract (`Howard_2019_test.tab`, SHA256 `ae0e96fa…6ad2`) has the columns
`SNP CHR BP A1 A2 FREQ BETA SE P N_cases N_controls`. The DataShare files have
`MarkerName A1 A2 Freq LogOR StdErrLogOR P`, with no chromosome, position or per-variant N. The
extract is therefore not either DataShare file as published, and how it was derived is not
recorded. Reading `A1` as the effect allele and `BETA` as the log odds ratio for A1 follows the
ReadMe and the framework mapping, but it is an assumption about an undocumented derivation.

## Effort

See `MANUAL_EFFORT_LOG_CORRECTION.md` in this folder.
