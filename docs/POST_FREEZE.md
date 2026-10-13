# Work after the thesis freeze

> **After `v1.0-thesis`. Not part of the thesis results.** Nothing on this page is in the
> code of this repository, and the `v1.0-thesis` tags were not moved. It is recorded so
> readers know about known problems and proposed fixes.

Sources: harmoniser branch `fix/indel-review-not-abort`, commit
`dae37a512cc4c6e42cb06c20c4d251eee17d8654` (commit message and `docs/DECISION_LOG.md`
entry DL-007 on that branch), and uncommitted post-freeze build-case files in the hub
worktree `validation/postfreeze-data`. Because the build-case files are **not committed**,
their numbers are marked [CONFIRM].

## 1. New build cases A, B, C

Three new local GWAS Catalog files were run through build resolution with the unchanged
DL-001 policy (truth labels from Catalog metadata). Letter-to-case mapping: [CONFIRM].

| Case | Study | Catalog-declared build | Resolver call | Gate | Score |
|---|---|---|---|---|---|
| [CONFIRM] A | GCST90016564 (irritable bowel syndrome) | GRCh37 | GRCh37, HIGH [CONFIRM] | proceed [CONFIRM] | correct [CONFIRM] |
| [CONFIRM] B | GCST90468117 | GRCh38 | GRCh38, MEDIUM [CONFIRM] | human review [CONFIRM] | correct [CONFIRM] |
| [CONFIRM] C | GCST90012181 | GRCh36 | unsupported, LOW [CONFIRM] | stop [CONFIRM] | acceptable abstention [CONFIRM] |

Unlike the frozen test set, these were sampled across chromosomes 1–22 (seeded reservoir,
10,000 variants) [CONFIRM].

## 2. Genome-wide indel failure

On the genome-wide GCST90016564 file (about 10.2 million rows), GWASLab trimmed a sequence
indel's alleles (`CAGGGT/CGGT → CAG/C`). The harmoniser recognised only the four SNV
outcomes, raised `GWASLabStateError` and **aborted the whole run**. Two attempts failed
this way, after 57 and 44 minutes. The chromosome-1 validation extracts contained no
sequence indels, so the gap had not been exercised. (Source: DL-007.)

This failure is present in the `v1.0-thesis` harmoniser in this repository.

## 3. Proposed fix: DL-007 (branch `fix/indel-review-not-abort`, commit `dae37a5`)

Status: **proposed**, intended for v1.1 if accepted.

- Sequence indels are not harmonised. They get `NOT_APPLIED_INDEL`, their original
  values are restored, reference status `INDEL_UNSUPPORTED`, and review reason
  `indel_unsupported`. They stay in H1 and are excluded from H2.
- Any other unsupported allele change gets `NOT_APPLIED_UNSUPPORTED`, with the original
  values restored and reason `allele_representation_unsupported`.
- I/D-coded indels (DL-005) and the DL-003 drop gate are unchanged; no threshold changed.
  Because the new reasons count as excluded, a file with many indels can exceed 5 % and
  be paused for review.

Verification recorded in DL-007 (2026-10-09):
- 18 new harmoniser tests, including an end-to-end case with `CAGGGT/CGGT`; harmoniser
  suite 120 passed.
- Howard, x37_controlled and study_y H1 and H2 SHA256 unchanged (Howard H2 `423eb965…`).
- Hub suite with the branch: 646 passed, 8 skipped, 1 failed (the tool-pin identity
  check, because the checkout is not at the pinned commit).
- **Not yet verified:** the genome-wide GCST90016564 rerun with the fix.

## 4. Release-test record

A later hub test run for the freeze snapshot was reported as 639 passed, 16 skipped,
0 failed, without a machine-readable report [CONFIRM] (source: uncommitted
`docs/validation/RELEASE_TEST_2026-10-09.md` in the hub working tree).
