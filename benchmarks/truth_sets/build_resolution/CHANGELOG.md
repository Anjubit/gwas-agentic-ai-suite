# Build-resolution truth set — changelog

## v2 — `build-resolution-v2-2026-09-30`

**This is a POLICY change, not a correction of biological truth.**

- Policy v1 trusted a metadata or header build label on its own. Policy v2 requires the label to be confirmed by reference
  coordinates (audit C2; decision DL-001 in `docs/DECISION_LOG.md`).
- `explicit_metadata_grch37`, `explicit_metadata_grch38`, `header_grch37` and `header_grch38`: `expected_decision` changed from
  `ALLOW_NEXT_STAGE` to `HUMAN_REVIEW_REQUIRED` for label-only runs. The old value is kept as `v1_expected_decision`.
  `expected_build`, fixture files and SHA256 values are unchanged.
- Added `*_validated` twins of those four fixtures. They use the same input bytes, with reference validation enabled against
  the new synthetic paired references, and expect HIGH → `ALLOW_NEXT_STAGE`.
- Added `label_coordinate_conflict`: a GRCh37 label on GRCh38 coordinates → `HUMAN_REVIEW_REQUIRED` with review reason
  `label_coordinate_conflict`.
- Every executable fixture now declares `resolver_options` and `references`, so how each expectation is produced is explicit.
- Coordinate placeholders are unchanged and remain disabled.

## v1 — `phase2a-build-resolution-2026-09-29`

Git tag `truth-set-v1`. Phase 2A results are reproducible by checking out that tag together with `gwas-build-agent` 1.0.0.
