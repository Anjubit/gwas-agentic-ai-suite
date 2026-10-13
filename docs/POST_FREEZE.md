# Work after the thesis freeze

> **After `v1.0-thesis`. Not part of the thesis results.** Nothing on this page is in the
> code of this repository, and the `v1.0-thesis` tags were not moved. It is recorded so
> readers know about known problems and proposed fixes.

Sources: harmoniser branch `fix/indel-review-not-abort`, commit
`dae37a512cc4c6e42cb06c20c4d251eee17d8654` (commit message and `docs/DECISION_LOG.md`
entry DL-007 on that branch), and the build-case results
`docs/validation/POSTFREEZE_NEW_DATA_build.json` on the hub branch
`validation/postfreeze-data` (commit `e26d3f8`). Values below are quoted from those files,
not recomputed. Neither is included in this repository.

## 1. New build cases A, B, C

Three new local GWAS Catalog files were run through build resolution with the unchanged
DL-001 policy (truth labels from Catalog metadata).

| Case | Study | Catalog-declared build | Status / call / confidence | Coordinate match rate | Gate | Score |
|---|---|---|---|---|---|---|
| A | GCST90016564 (irritable bowel syndrome) | GRCh37 | RESOLVED / GRCh37 / HIGH | GRCh37 0.993003, GRCh38 0.007808 | PROCEED | CORRECT |
| B | GCST90468117 (breast cancer) | GRCh38 | RESOLVED / GRCh38 / MEDIUM | GRCh38 0.946923, GRCh37 0.009186 | HUMAN_REVIEW | CORRECT |
| C | GCST90012181 (type 2 diabetes) | GRCh36 | UNSUPPORTED / none / LOW | GRCh37 0.0001, GRCh38 0.0 | STOP | ACCEPTABLE_ABSTAIN |

Summary in the file: 2 CORRECT, 1 ACCEPTABLE_ABSTAIN, no critical findings.

Sampling (all three cases): `seeded_reservoir`, seed 42, sample size 10,000, chromosomes
1–22, `complete: false`. Usable variants: A 9,885,498; B 12,781,522; C 577,007. Unlike the
frozen test set, these are genome-wide files rather than chromosome-1 extracts.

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

## 4. Test run of this repository

The hub test suite run inside this repository on 2026-10-13 gave **641 passed, 14 skipped,
0 failed** (see [GETTING_STARTED](GETTING_STARTED.md#5-tests)), and the Howard baseline run
reproduced H2 SHA256 `423eb965…fd1d`.
