# Phase-2 Scientific Known-Answer Test Specification

These are specifications, not executed scientific validation and not claims of current behavior. Truth sets must store immutable source rows, reference bundle IDs/checksums, expected full output rows, expected disposition, and an expert-reviewed rationale.

| Case | Required expected behavior |
|---|---|
| Allele swap | EA/OA swap is explicit; beta changes sign, OR becomes reciprocal, EAF becomes 1-EAF where present; p/SE remain unchanged; REF/ALT remain reference-derived |
| Strand complement | Allele bases complement; effect orientation and associated statistics remain tied to EA; exact expected output is reference checked |
| Swap + complement | Both transformations recorded in correct order; beta/OR/EAF transformations occur exactly once |
| Beta sign | Sign flips if and only if effect allele orientation swaps |
| OR inversion | New OR equals `1 / old_OR` if and only if effect orientation swaps; invalid/nonpositive OR rejects |
| EAF inversion | New EAF equals `1 - old_EAF` if and only if effect orientation swaps; boundaries included |
| Palindromic variant | A/T and C/G cases test resolvable frequency evidence, missing frequency, near-0.5 ambiguity, ancestry mismatch, review/exclusion policy |
| Duplicate variants | Exact and conflicting duplicates have deterministic retained/rejected dispositions and preserved source row IDs |
| Multiallelic variants | Decomposition/acceptance policy is explicit; unsupported representations never silently collapse |
| Unmapped variant | No coordinate/rsID fabrication; row is excluded or reviewed with reason |
| Liftover | Unique mappings use verified target coordinate/REF/ALT; zero/multiple mappings stop or review; source and target IDs preserved |
| Unknown build | `BuildResolutionV1` cannot use PROCEED and no scientific job is created |
| Ambiguous build | Blocking human review; evidence and alternatives are preserved |
| Conflicting evidence | Explicit metadata/reference disagreement is surfaced and cannot proceed automatically |

Property/invariant tests should also assert row-count accounting, immutable row IDs, no mixed builds, no EA/OA-to-REF/ALT inference, round-trip schema stability, transformation counts matching row-level audit records, and exact dataframe written matching the validated dataframe.

Phase 2 must validate both unit behavior and one controlled end-to-end adapter path. A library's internal corrected object is insufficient: assertions must inspect the exact artifact consumed downstream.
