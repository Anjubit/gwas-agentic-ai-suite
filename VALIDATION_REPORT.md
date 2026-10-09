# Validation Report — v1.0.0

Validation performed in the build environment on 2026-08-28.

- Python source compilation: PASS
- `pyproject.toml` parsing/version check: PASS (`1.0.0`)
- Editable installation with existing local build dependencies: PASS
- CLI version check: PASS (`gwas-build-agent 1.0.0`)
- CLI `doctor`: PASS
- Pytest suite: **44 passed**
- Manual reference-index creation: PASS
- Manual reference-backed GRCh38 inference: PASS (150/150 GRCh38 reference-coordinate matches; 0/150 GRCh37)
- Batch report generation (JSON/TSV/HTML): PASS
- Direct raw `.txt.gz` reference loading: PASS
- Real renamed GRCh37 GWAS, 1,000 sampled / minimum 1,000: completed without
  exception; `UNKNOWN` because 958 variants were evaluable
- Real renamed GRCh37 GWAS, 2,000 sampled / minimum 1,000: PASS
  (`BUILD_INFERRED`, `GRCh37`, `HIGH`; 1,911/1,946 GRCh37 exact matches)
- Real blinded GWAS Catalog `GCST90429846` with metadata-established GRCh38
  truth: PASS (`BUILD_INFERRED`, `GRCh38`, `HIGH`; 1,838/2,000 GRCh38 exact
  matches, 0/2,000 GRCh37 exact matches; runtime 443.82 seconds)

## What this does not prove

These tests demonstrate software behavior, synthetic coordinate inference, one
real GRCh37 validation, and one real GRCh38 validation. They do not establish
universal accuracy on every GWAS summary-statistics format or reference panel.
Before a scientific release, benchmark a broader independently labelled
collection, preferably including a substantial GWAS Catalog subset and
comparison with established tools.
