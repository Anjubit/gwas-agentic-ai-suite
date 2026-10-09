# Changelog

## 1.3.0 — 2026-09-30

- `build-position-index`: one-off compact position index (`.gbaidx`) for a raw
  reference table: sorted rsID numbers with packed chr:pos, and sorted unique
  coordinates, memory-mapped and searched by binary search; the header records
  the source table SHA256 and the same scanned/valid/malformed counts as streaming;
- indexes are detected by signature and give lookups identical to streaming the
  source table (tested), without reading the 1 GB table per run;
- new dependency: numpy.

## 1.2.0 — 2026-09-30

- coordinate inference samples variants with a seeded reservoir sample over the
  whole file (default 10,000 variants, seed 42) instead of the first rows; the seed,
  usable-row count, sampled chromosomes and a sample digest are recorded in
  `diagnostics.sampling` (gwas-agentic-ai audit M4);
- optional result cache (`cache_dir` / `--cache-dir` / `$GWAS_BUILD_AGENT_CACHE_DIR`)
  keyed by summary and reference SHA256, configuration and version.

## 1.1.0 — 2026-09-30

Behaviour change (gwas-agentic-ai audit C1/C2):

- metadata/header/filename labels are `LOW` confidence with `requires_review`
  until reference coordinate validation confirms them;
- requested coordinate validation that is `UNKNOWN`, `AMBIGUOUS` or `ERROR` no
  longer falls through to the label's confidence; it yields `LOW` with a
  `coordinate_validation_<status>` review reason and keeps the validation
  warnings and diagnostics;
- `HIGH` now requires a best match rate >= 0.95 (was 0.90) with margin >= 0.20;
- results carry `requires_review` and `review_reasons`.

## Unreleased

- add a responsive, fully offline scientific HTML dashboard for build results;
- add optional `detect --output` run bundles containing `result.json`,
  `run_manifest.json`, and `html/index.html`;
- escape all file-derived and user-controlled values rendered in HTML;
- resolve reference providers from validated SQLite/gzip signatures;
- support direct `.tsv`, `.txt`, `.tsv.gz`, `.txt.gz`, and `.bgz` mappings;
- support the `SNPID/rsID/CHR/POS/NEA/EA` layout, preferring `rsID`;
- stream each raw reference once while retaining only sampled GWAS hits;
- preserve existing SQLite indexes through an adapter;
- replace raw `sqlite3.DatabaseError` failures with structured reference errors;
- expose provider, overlap, malformed-row, and concordance diagnostics;
- add CLI aliases/options for all configurable inference thresholds.

## 1.0.0

- deterministic metadata/header/filename build detection;
- GRCh37/GRCh38 alias normalization and unsupported-build handling;
- reference-backed coordinate concordance with SQLite indexes;
- safe `UNKNOWN` and `AMBIGUOUS` outcomes;
- batch folder scan and HTML/TSV/JSON reports;
- metadata sidecar-name sanity check;
- CLI commands for detection, scan, reference indexing and installation diagnostics;
- test suite, Dockerfile, GitHub Actions and user documentation.
