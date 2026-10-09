# Phase 2B rerun on the fixed stack (2026-09-30)

**Question:** do the Phase 2B results change once the audit fixes are applied (C3/DL-002 p-value scale, M9 positions,
M1/M2 palindromes, M3/DL-003 drop gate)?

**Method:** The Phase 2B governed input `benchmarks/truth_sets/harmonisation/fixtures/grch37_reference_cases.tsv` (5 real
GRCh37 rows) was run through `run_canonical_grch37.py` with the same mapping, study, QC profile and reference bundle as the
real adapter test.

| Run | Harmoniser | Environment | Checksummed GRCh37 references |
|---|---|---|---|
| Old | Phase 2B commit `80e3135` (tag `audit-baseline-2026-09-30`), exported with `git archive` | GWASLab 4.1.6 | same assets as the new run |
| New | `fix/drop-gate` `ede0af1` | same | same |

Outputs were compared row by row by `source_row_id`.

**Result:**
- Canonical rows 5 → 5; filtered rows 3 → 3.
- Every allele, beta, OR, EAF, Z, p-value, position, rsID and filter decision is identical.
- The only difference is row 4 (4:41200698, C/G, EAF 0.886), the one palindromic row. GWASLab had classified it as
  reference-aligned and did not swap it, so its values are unchanged. Its labels change:
  - `reference_alignment_status`: `REFERENCE_ALIGNED` → `PALINDROMIC_AMBIGUOUS`
  - `allele_transformation`: `NO_CHANGE` → `NOT_APPLIED_PALINDROMIC`
  - review reason: `strand_ambiguous_requires_review` → `palindromic_ambiguous`

  It was excluded and reviewed in both runs.
- Values reported in `PHASE2B_REPORT.md` §9 are reproduced. For example, 1:226580387 gives G/T, beta +0.0220188750943,
  EAF 0.16725898.

**New information the old run did not produce:**
- Drop gate: 2 of 5 rows (40 %) are excluded for non-palindrome reasons (`missing_core_fields`, `dbsnp_no_match`,
  `dbsnp_mismatch`), so `requires_review=true`. This is expected for a 5-row fixture built from edge cases.
- Palindrome policy: 1 palindrome quarantined, 0 resolved (EAF rule off).

**Regression caught by the rerun:** the first rerun showed EAF text such as `0.26683` → `0.2668299973011017` on
non-palindromic rows. The palindrome policy was upcasting GWASLab's float32 EAF column. It was fixed in `ede0af1` with a
regression test, and the rerun above is after that fix.

**Conclusion:** The Phase 2B scientific results stand. The earlier run is now verified on a reproducible, locked
environment. The fixes change only labels (palindrome), add reporting (drop gate), and would change results only for
inputs that exercise the fixed defects (swapped palindromes, non-integer positions, mis-scaled p-values), none of which
occur in this fixture.
