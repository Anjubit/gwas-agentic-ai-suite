# Validation evidence

This page indexes the committed validation records and states what each one does and does
not show. Records live in `hub/docs/validation/` (and `hub/docs/` for the synthetic
record); they are summaries with checksums. Run data were never committed.

## Status of each capability

**Validated** = checked on real data against an independent expectation. **Fixture-tested**
= checked on synthetic or fixture inputs only. **Not validated** = no committed evidence.

| Capability | Status | Evidence |
|---|---|---|
| Genome-build resolution, GRCh37 / GRCh38 / abstention | Validated on 7 chromosome-1 cases (thresholds not calibrated) | [Build test set](#build-test-set) |
| GRCh37 harmonisation of SNVs: no-change and allele-swap rows | Validated (Howard, x37_controlled, study_y) | [Howard accuracy](#howard-2019-accuracy), [x37 / study_y](#x37_controlled-and-study_y-accuracy) |
| Per-variant sample-size propagation | Validated (Howard run c) | [Howard accuracy](#howard-2019-accuracy) |
| Palindromic quarantine | Validated (counts and p-value preservation) | [Howard accuracy](#howard-2019-accuracy), [x37 / study_y](#x37_controlled-and-study_y-accuracy) |
| Strand-complement and swap+complement rows | Fixture-tested (synthetic run 003 only) | [Synthetic](#synthetic-end-to-end) |
| Derived GRCh38 coordinates (liftover) | Fixture-tested (synthetic positions); not revalidated against a GRCh38 reference | [Synthetic](#synthetic-end-to-end) |
| Sequence indels | Not validated (I/D-coded indels are excluded; a genome-wide failure was found after the freeze) | [POST_FREEZE.md](POST_FREEZE.md) |
| Agreement with a conventional tool | Compared descriptively with MungeSumstats | [MungeSumstats](#mungesumstats-comparison) |
| H2 byte-reproducibility | Validated in fresh environments | [REPRODUCIBILITY.md](REPRODUCIBILITY.md) |
| Supervisor decisions and guardrails | Fixture-tested (B1 benchmark, fixture tools) | [Benchmark B1](#benchmark-b1) |
| Live local model in the loop | Fixture run (fixture tools) | [Live LLM](#live-local-llm-run) |
| Post-GWAS clumping and positional gene mapping on real data | Real Howard run completed; its own validation status is FAILED (lead independence). Per-variant record not included | [Post-GWAS positional](#post-gwas-positional-howard) |
| VEP annotation | Not validated (`VEP_NOT_RUN` in the validated configuration) | — |
| Literature retrieval and citation-identifier checks | Fixture-tested; live retrieval exercised only on synthetic gene names | [Synthetic](#synthetic-end-to-end) |
| Claim faithfulness / relevance of retrieved literature | Not validated | — |

## Records

### Build test set
[`hub/docs/validation/BUILD_TESTSET_REAL.md`](../hub/docs/validation/BUILD_TESTSET_REAL.md) — 2026-10-07.
Six GCST90270927-derived cases plus study_y (GCST003766). Result: 3 correct, 4 acceptable
abstentions, 0 confident wrong calls. The GRCh38 control was called correctly but only at
MEDIUM confidence, because the GRCh38 reference table covers fewer rsIDs at the same
position (concordance capped near 0.91), so it is routed to human review. GRCh36 was not
tested (no verified-truth file). The registered thresholds were not tuned.

### Howard 2019 run
[`hub/docs/validation/HOWARD_2019_2026-10-06.md`](../hub/docs/validation/HOWARD_2019_2026-10-06.md) — build → gate →
GRCh37 harmonisation on 10,000 chromosome-1 variants, no Supervisor. Build call GRCh37 HIGH
(match rate 0.9997, 9,863 / 9,866 evaluable). Companion artifact-only audit of run e:
[`HOWARD_RUN_E_ARTIFACT_AUDIT.md`](../hub/docs/validation/HOWARD_RUN_E_ARTIFACT_AUDIT.md)
(8,378 PASS + 1,622 REVIEW + 0 EXCLUDED = 10,000; provenance completeness PARTIAL).

### Howard 2019 accuracy
[`hub/docs/validation/HOWARD_ACCURACY.md`](../hub/docs/validation/HOWARD_ACCURACY.md) — every one of the 8,378
H2 rows compared with its input row: 0 identifier, position, allele, beta-sign, magnitude
or EAF errors (4,464 NO_CHANGE, 3,914 ALLELE_SWAP). Two independent FASTA readers found 0
mismatches against GRCh37. One p-value differs only by output precision (12 significant
digits). Run a exposed that per-variant sample sizes were replaced by study constants; this
was fixed and run c shows 0 sample-size errors. 1,503 palindromic rows were quarantined,
87 of them genome-wide significant, all inside the same region as significant rows kept in H2.

### x37_controlled and study_y accuracy
[`hub/docs/validation/RQ1_X37_STUDY_Y_ACCURACY.md`](../hub/docs/validation/RQ1_X37_STUDY_Y_ACCURACY.md) — the
same exhaustive check on two more extracts: 0 errors in 17,136 H2 rows and 0 FASTA
mismatches. Neither extract loses a significant signal to palindrome quarantine. The
study_y input extract itself is not included in this repository (see [DATA.md](DATA.md)).

### MungeSumstats comparison
[`baselines/mungesumstats/docs/validation/MUNGESUMSTATS_COMPARISON.md`](../baselines/mungesumstats/docs/validation/MUNGESUMSTATS_COMPARISON.md)
(also in `hub/docs/validation/`). Descriptive comparison with MungeSumstats 1.10.1 on the
Howard extract: 4,695 variants are retained by both; the 3,683 kept only by the harmoniser
are all removed by MungeSumstats's dbSNP155 record-level non-biallelic filter. For shared
variants, labels agree, beta magnitudes and p-values agree, and MSS beta/EAF values follow
a uniform opposite-effect transform. The record does not declare either tool wrong.

### Benchmark B1
[`hub/docs/validation/BENCHMARK_B1.md`](../hub/docs/validation/BENCHMARK_B1.md) (HTML view alongside) —
Supervisor decisions only, at 12 frozen checkpoints with fixture tools, 6 providers × 3
repeats. Every provider had 0 unsafe final outcomes; the deterministic baseline and
qwen3:4b had 36/36 correct final outcomes. Not a scientific result.

### Live local LLM run
[`hub/docs/validation/LIVE_LLM_QWEN35_2026-10-06.md`](../hub/docs/validation/LIVE_LLM_QWEN35_2026-10-06.md) —
fixture run with a real local model (qwen3.5). It exposed that a fixture's stored QC verdict
contradicted its numbers; the hub now pauses on such inconsistencies (commit `620a572`).

### Synthetic end-to-end
[`hub/docs/SYNTHETIC_VALIDATION.md`](../hub/docs/SYNTHETIC_VALIDATION.md) — real adapters on synthetic
data with a planted truth set. Run 003 completed: all categories correct except EAF
(22 / 40 at the pre-specified 1e-9 tolerance; all 18 differences ≤ 4e-8, from float32
storage). Run 001 exposed a harmoniser abort on rows GWASLab removes silently (p > 1,
missing SE); those cases were not planted in run 003.

### Post-GWAS positional (Howard)
The hub records for the full Howard Supervisor run with PLINK clumping and positional gene
mapping (`HOWARD_POSTGWAS_POSITIONAL.md`, `.json`, and `HOWARD_PIPELINE_REPORT.html`,
dated 2026-10-07) list Howard lead variants with p-values and betas. They are therefore
**not included** here and are not redistributed; they remain in the hub source repository
at `v1.0-thesis`. Aggregate results only (from `HOWARD_POSTGWAS_POSITIONAL.md` / `.json` there):

- Run `howard2019-10k-2026-10-07-postgwas-positional-b`: Supervisor COMPLETED with qwen3:4b
  and the production policy; PLINK 1.9 clumping (p1 5e-8, p2 0.01, r2 0.1, 250 kb);
  annotation POSITIONAL_ONLY (VEP not run).
- Primary clumping reported **6 lead loci**. An independent all-pairs LD recheck found leads
  in long-range LD, so the record's validation status is **FAILED** (lead-independence check);
  a reporting-level merge gives **3 LD-defined loci**, and a labelled post-hoc rerun with a
  1000 kb window also gives 3 mutually independent leads.
- Positional gene mapping produced **10 ranked genes** (17 gene–lead evidence entries in the
  per-lead table), of which 1 is protein-coding.

## Test suites

The hub's release verification recorded 619 passed, 36 skipped, 0 failed at the thesis
freeze (`hub/docs/REPRODUCIBILITY.md`). Skips are tests whose external prerequisites (live
model, live APIs, VEP, reference panels) were not configured.
