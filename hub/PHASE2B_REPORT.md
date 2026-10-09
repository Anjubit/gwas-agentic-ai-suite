# Phase 2B Report — Harmonisation Scientific Correction and Validation

Date: 2026-09-30

## 1. Baseline state

- `gwas-agentic-ai` baseline commit: `87f4317e60eff5eb50484851142f3f2ecd87e265`
- Verified Phase 2A baseline before changes: 43 passed, 4 skipped; Python 3.11.15; clean `main`.
- Harmoniser pre-Phase-2B state: unborn `main`, 60 staged files, 8,453 inserted lines, nine pre-existing whitespace warnings.
- Authorized preservation commit: `36950affa1b881c609ef8f992822bc5f034cb343` (`chore: preserve pre-Phase-2B harmonisation baseline`).
- Correction branch: `phase2b/harmonisation-correction`, created exactly at the baseline commit.

## 2. Harmonisation dataflow discovered

The authoritative runner reads strings, resolves a mapping, locally normalizes fields, constructs GWASLab `Sumstats`, runs `basic_check`, `check_ref`, dbSNP assignment, local QC, liftover, and writes canonical/filtered/review artifacts. `basic_check()` can reorder rows. `check_ref()` classifies reference relationship but does not itself change alleles or allele-specific statistics. See `docs/HARMONISATION_DATAFLOW.md`.

## 3. Audit defect reproduced

The audit risk was confirmed with a refinement: the old runner did not call the GWASLab correction function at all. A real GRCh37 row was classified as needing a swap, while the written artifact remained:

- EA/OA: `T/G`
- beta: `-0.0220188750943`
- EAF: `0.832741`

Calling GWASLab's supported correction produced:

- EA/OA: `G/T`
- beta: `+0.0220188750943`
- EAF: approximately `0.16725898`

The old written artifact retained the uncorrected values. A separate defect was reproduced because GWASLab reordered five rows while statuses were copied to the local dataframe by position.

## 4. Scientific changes made

- Created immutable ordinal `source_row_id` before scientific transformation.
- Replaced positional state transfer with exact, unique, coverage-checked row-ID alignment.
- Separated `check_ref()` classification from one explicit `flip_allele_stats()` correction.
- Propagated GWASLab-authoritative EA, NEA/OA, EAF, beta, OR, SE, Z, CHR, POS and status.
- Added explicit transformation classification and fail-closed unexpected transformation handling.
- Added explicit reference-alignment classification; mismatch is excluded and rejected by the integration adapter.
- Preserved source identifier separately and populated canonical rsID/source/backfill fields.
- Kept REF/ALT missing rather than deriving them from EA/OA.
- Routed palindromic, duplicate and multiallelic-style rows to review and excluded them from analysis-ready filtered output.
- Preserved liftover as coordinate conversion distinct from allele/reference validation.
- Added input/config/output hashes and scientific-correction summaries to native provenance.

## 5. Files modified in the authoritative harmoniser

- `scripts/run_canonical_grch37.py`
- `src/gwas_pipeline/harmonize.py`
- `src/gwas_pipeline/gwaslab_bridge.py` (new)
- `reference_bundles/reference-bundle.anju.yaml`
- `tests/conftest.py`
- `tests/test_canonical_backfill_regression.py`
- `tests/test_gwaslab_bridge.py` (new)
- `tests/test_harmonisation_or_regression.py` (new)

No Phase 2B correction has been committed.

## 6. Contract changes

The integration repository adds `HarmonisationRequestV1`, `HarmonisationPort`, and `AuthoritativeHarmonisationAdapter`. The request embeds the complete governing `BuildResolutionV1`. The current adapter permits only `RESOLVED` + `PROCEED` + GRCh37 for the exact same input SHA256 and requires all bundle assets in a checksummed registry.

The dataset result remains `CanonicalSumstatsV1`; run detail remains `HarmonisationManifestV1`. No implementation-specific GWASLab object crosses the adapter.

## 7. Transformation semantics

- Swap: exchange EA/OA; beta and Z sign change; OR reciprocal; EAF becomes `1-EAF`.
- Complement only: complement allele strings; beta/OR/EAF unchanged.
- Swap plus complement: complement and exchange; beta/Z sign, OR reciprocal and EAF inversion apply.
- Corrections are delegated to GWASLab once, then copied by row identity. The adapter does not transform values.
- Beta is taken from source when present. When beta is missing and positive OR is present, the legacy normalizer derives `log(OR)`; OR is retained. No OR is derived from beta.
- Independent beta and OR disagreement is preserved; no unreviewed tolerance was invented.

## 8. Truth-set cases

The registry contains all 20 required cases in `benchmarks/truth_sets/harmonisation/manifest.yaml`, with fixture SHA256, reference state, expected written output, QC/review state, provenance, scientific basis, and review status. Synthetic contract cases are explicitly separated from real reference-backed regression cases.

Real reference-backed evidence currently covers unchanged, swap, beta sign, OR inversion, EAF inversion, palindromic review, reference mismatch, rsID backfill/no-match, successful/failed liftover, and row-reorder safety. Complement-only and swap-plus-complement loci remain pending validated reference-backed fixtures.

## 9. Artifact-level results

All scientific regression tests invoke the real runner, use GWASLab 4.1.6, write compressed TSV outputs, reload them, and assert written values.

| Case | Input | Reloaded canonical output |
|---|---|---|
| Swap/beta/EAF | T/G; beta -0.0220188750943; EAF 0.832741 | G/T; beta +0.0220188750943; EAF 0.16725898 |
| OR swap | T/G; OR 1.2; derived beta log(1.2); EAF 0.2 | G/T; OR 0.8333333333; beta -log(1.2); EAF 0.8 |
| dbSNP backfill | missing source ID at GRCh37 2:61997577 | original missing; `snp_id`/`canonical_rsid` = rs1000019; backfilled true |
| Liftover success | GRCh37 1:226580387 | derived GRCh38 1:226392686 with same row ID; not claimed as GRCh38 allele validation |
| Liftover failure | source row 5 | CHR/POS missing, `UNMAPPED_LIFTOVER`, excluded |
| Reference mismatch | GRCh37 1:226580387 C/G | explicit `REFERENCE_MISMATCH`, excluded; adapter refuses handoff |

## 10. Test results by category

Final configured results before pre-commit review:

- Contract and agent architecture tests: 20 passed.
- Build-resolver integration tests: 23 passed.
- Build-resolver real coordinate scientific tests: 4 skipped.
- Harmonisation adapter/registry tests in `gwas-agentic-ai`: 7 passed, including one real governed adapter run.
- Complete `gwas-agentic-ai`: 50 passed, 4 skipped.
- Authoritative harmoniser legacy readiness/build tests: 4 passed.
- Harmoniser unit/regression tests: 17 passed.
- Harmoniser real reference-backed artifact tests: 3 passed.
- Complete authoritative harmoniser: 24 passed, 0 skipped when the GRCh37 reference bundle is configured.

No combined scientific accuracy score was calculated.

## 11. Real scientific validation performed

- GRCh37 FASTA-backed reference classification and allele/statistic correction.
- GRCh37 dbSNP build 157 confirmation, backfill, conflict and no-match behavior.
- Real written-artifact beta, OR, EAF, allele, identifier and row-identity assertions.
- Chain-backed success and failure behavior for the controlled liftover rows.
- Full governed adapter execution using the exact build-approved input and checksummed five-asset registry.

## 12. Scientific validation not performed

- No independently reviewed status-category-4 complement-only locus.
- No independently reviewed status-category-5 swap-plus-complement locus.
- No full GRCh38 reference/allele validation.
- No scientifically calibrated beta/OR consistency tolerance.
- No allele-frequency-assisted palindromic orientation policy.
- No supported multiallelic decomposition.
- No post-GWAS, literature, agent, HPC or end-to-end validation.
- The four build-resolver coordinate truth cases remain skipped because independently reviewed case configuration is unavailable.

## 13. Reference assets used

- `human_g1k_v37.fasta`: SHA256 `2f9cd9e853a9284c53884e6a551b1c7284795dd053f255d630aeeb114d1fa81f`
- FASTA index: `04aa12dcb4e7131d9c7361082bfd02f8415ee11e956bf358a339f0d3c54180ab`
- dbSNP build 157 GRCh37.p13: `13c9973947067c9ffbade53c0c53975614ce4f187e9dc4214ee3852b33dc4d3a`
- dbSNP index: `2644c728dd687880e1b2906e54c4e96eda7d9a0ca8f179d8ee1d02da3f404fee`
- hg19-to-hg38 chain: `5c0598e500ceb5a78c73086929e8ef993aec309bcafb595139b53d440b125a1d`

Checksums establish byte identity, not independent biological curation.

## 14. Provenance captured

Input/config/output SHA256, governing build-resolution hash, source row identity, pre/post statuses, transformations/counts, dbSNP identity/version, chain identity, reference identities/checksums, repository/commit, dirty-state warning, runtime, row counts, review/exclusion counts, warnings and errors are captured across the native metadata and versioned contracts.

## 15. Known limitations

- The authoritative direct legacy runner can still be invoked without `BuildResolutionV1`; only the integration adapter is governed. It records this distinction explicitly.
- GRCh37 is the only scientifically validated canonical target.
- Derived GRCh38 is coordinate-only and cannot feed VEP as a validated REF/ALT artifact.
- REF/ALT are intentionally missing.
- Current source position normalization rounds numeric inputs; this inherited behavior remains a scientific concern.
- P-value log transformation still depends on source-column naming.
- CI-derived SE assumes 95% intervals.

## 16. Unresolved scientific decisions

- Select and independently review real complement-only and swap-plus-complement variants.
- Define an approved beta/OR consistency policy and numerical tolerance.
- Decide whether reviewed duplicates should later be deterministically collapsed and by what rule.
- Define any ancestry/reference-frequency policy for palindromic variants.
- Decide whether REF/ALT should come from GWASLab, a normalized variant representation, or a separate reference-backed service.
- Independently curate the local reference identities beyond checksumming.
- Decide whether derived liftover should remain in this runner or become a separate validated stage.

## 17. Git status

- `gwas-harmonization-main`: branch `phase2b/harmonisation-correction`; baseline HEAD `36950affa1b881c609ef8f992822bc5f034cb343`; Phase 2B changes uncommitted.
- `gwas-agentic-ai`: branch `main`; Phase 2B adapter, fixtures, tests and documentation uncommitted.

Final exact status/diff/check output is presented at the pre-commit review gate.

## 18. Recommended Phase 2C task

After Phase 2B review and commits, Phase 2C should define and validate the canonical harmoniser-to-post-GWAS handoff only. It should consume the accepted `CanonicalSumstatsV1`, require no review/mismatch rows, require explicit compatible build and ancestry/reference configuration, and validate PLINK clumping plus VEP prerequisites. It must not start literature or agent work.
