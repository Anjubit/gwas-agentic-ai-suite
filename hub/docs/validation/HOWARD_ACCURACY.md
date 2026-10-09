# Howard 2019 accuracy check (Job A) — runs a and c, 2026-10-06

> Validation record (summary only). The check scripts and outputs are kept locally and not committed. This is
> an exhaustive software-accuracy check of the harmonised output against its own input and the GRCh37
> reference. It is not biological validation.

## Inputs

| Item | Value |
|---|---|
| Input | `Howard_2019_test.tab` (10,000 rows, chromosome 1), SHA256 `ae0e96fa7fc0791b59e1f2dc46463ab56702b793ec11ff74f572d3ee6d386ad2` |
| H2 (analysis-ready) | run `howard2019-10k-2026-10-06-a`, 8,378 rows, SHA256 `b17db7b6efaf45621ecec97c3b3025989d87050a277b8c3edb60ff26eaee2f20` |
| H1 (full) | 10,000 rows, SHA256 `a01ff538055ed09f5f84c48820210fec4f3df4763aa89029ffb971aecb43d47e` |
| FASTA | `human_g1k_v37.fasta` (GRCh37, the harmoniser's registered reference), SHA256 `2f9cd9e853a9284c53884e6a551b1c7284795dd053f255d630aeeb114d1fa81f` |

Each H2 row is matched to its input row through `source_row_id` (`row-<n>` = n-th data row). The expected values
per transformation class are computed independently from the input:
- NO_CHANGE: EA = A1, OA = A2, beta = BETA, EAF = FREQ.
- ALLELE_SWAP: EA = A2, OA = A1, beta = −BETA, EAF = 1 − FREQ.
- Complement classes: alleles complemented, statistics as above. None occur here.

## (i) Exhaustive H2-vs-input comparison (all 8,378 rows)

| Check | NO_CHANGE (4,464 rows) | ALLELE_SWAP (3,914 rows) |
|---|---|---|
| Identifier, chromosome, position (and original position) | 0 errors | 0 errors |
| Effect / other allele | 0 errors | 0 errors |
| Beta sign | 0 errors | 0 errors |
| Beta magnitude (relative tolerance 1e-9) | 0 errors; max relative deviation 4.5e-12 | 0 errors; max 4.5e-12 |
| EAF (absolute tolerance 1e-6) | 0 errors; max deviation 3.5e-8 | 0 errors; max 6.8e-8 |
| Standard error (exact decimal) | 0 errors | 0 errors |
| p-value (exact decimal) | 0 errors | **1 difference** (see finding 2) |
| n_cases / n_controls vs per-variant input N, run a | **4,464 differ** (finding 1) | **3,914 differ** |
| n_cases / n_controls vs per-variant input N, run c (after the fix) | **0 errors** | **0 errors** |

The strand-complement classes are absent from this extract (0 rows), so they are not validated here; see
`docs/SYNTHETIC_VALIDATION.md` for planted complement cases.

## (ii) Independent GRCh37 reference check (all H2 SNVs)

All 8,378 H2 rows are SNVs; the I/D-coded indels were excluded from H2 upstream. The harmoniser's
`REFERENCE_ALIGNED` status is GWASLab STATUS digit 0, meaning the non-effect allele equals the reference base, and
ALLELE_SWAP rows are flipped into that orientation. The check therefore compares the GRCh37 base at CHR:POS with
`other_allele`.

| Reader | SNVs checked | `other_allele` = GRCh37 base | Mismatches |
|---|---|---|---|
| pysam 0.22.1 `FastaFile.fetch` (harmoniser environment) | 8,378 | 8,378 | **0** |
| Independent pure-Python `.fai` offset reader (hub environment) | 8,378 | 8,378 | **0** |

## (iii) Quarantined palindromic variants (from H1)

| | Count |
|---|---|
| Palindromic (A/T, C/G) rows quarantined (`palindromic_ambiguous`, REVIEW) | 1,503 (0 in H2) |
| … with p < 5e-8 | **87** |
| … with p < 1e-5 | **94** |
| p-value in H1 equals input (exact) | 1,503 / 1,503 |

All 87 genome-wide-significant palindromic variants lie at chr1:72,513,118–74,061,909, inside the same region as
the 443 significant rows kept in H2. The quarantine (EAF rule disabled, `palindrome_eaf_rule=false`) therefore
removes them from the analysis-ready set, but does not remove the locus.

## Findings

### 1. Per-variant sample sizes were replaced by study-level constants (validation finding, fixed)

**Found in run a.**
- The input carries per-variant `N_cases` / `N_controls` with three distinct pairs: 248,747/563,180 (7,296 rows), 121,198/329,421 (1,051) and 247,750/556,822 (595).
- Every H2 row had `n_cases` 246,363 and `n_controls` 561,190 from `configs/run_configs/howard2019/study.yaml`, with `total_n` and `neff` derived from them.
- **Root cause:** the harmoniser had no mapping for per-variant N, so it always used the study-config constants.
- Alleles, effects and p-values were unaffected.

**Fix (2026-10-06):**
- **Harmoniser** commit `0b9273928612f97e3f59ad0a15b5be63eb086518` (tag `v0.3.1-per-variant-n`, branch `feat/per-variant-sample-size`):
  - optional `n_cases` / `n_controls` mapping keys, mapped together or not at all;
  - per-row counts, with per-row `total_n` and `neff`;
  - rows with missing or non-integer counts are excluded (`missing_sample_size` / `invalid_sample_size`) and never substituted;
  - study-level counts are used only when no N columns are mapped;
  - a new H1/H2 column `sample_size_source`.
- **Hub:**
  - the Howard mapping maps `N_cases` / `N_controls`;
  - the harmonisation manifest records `run_flags.sample_size_source` and fails closed if it is absent;
  - the harmoniser pin was updated;
  - a real-harmoniser test checks that row-varying N survives into the written H2.

**Verified on run c** (`howard2019-10k-2026-10-06-c`, harmoniser at the new pin, `sample_size_source: per_variant`):
- 0 n_cases / n_controls errors in all 8,378 H2 rows.
- Status COMPLETED, with the same 8,378 PASS / 1,622 REVIEW / 0 EXCLUDED as run a; no row lacked N.
- Every other check is identical to run a.
- H2 SHA256 changes (`423eb965…fd1d`) because of the corrected N values and the new column.

### 2. Output precision of floating-point values (known tolerance, accepted)

- The harmoniser writes floating-point values with 12 significant digits.
- **p-values:** one row (rs11209943) changed, from input `1.9799999999999998e-23` to `1.98e-23`.
  - That is a relative change of 1.5e-16, one double-precision step; the two values are not the same float.
  - All other 8,377 p-values are exactly equal to the input.
- **Beta:** the same 12-digit output gives the maximum relative deviation of 4.5e-12 shown above.
- Both are accepted as known output-precision tolerances. They are not scientific errors.

### 3. No orientation errors

No allele, sign, magnitude, frequency or reference-orientation error was found in any of the 8,378 analysis-ready rows
in run a or run c.
