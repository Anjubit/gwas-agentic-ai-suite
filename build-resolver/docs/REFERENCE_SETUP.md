# Reference Setup

Reference-backed inference is only as good as the reference resources used.

## Required logical schema

Prepare one table for GRCh37 and one for GRCh38. Each must contain:

```text
variant_id    chromosome    position
rs123         1             123456
```

Accepted header aliases include `variant_id/rsid/SNP`, `chromosome/CHR`, and `position/POS/BP`.

The following real-style layout is supported directly:

```text
SNPID    rsID    CHR    POS    NEA    EA
```

When both `SNPID` and `rsID` are present, `rsID` is selected for lookup.

## Use raw references directly

Supported formats are:

- `.tsv`
- `.txt`
- `.tsv.gz`
- `.txt.gz`
- gzip-compatible `.bgz`

Files must be tab-delimited. The resolver checks the actual SQLite or gzip file
signature rather than trusting only the extension. Each raw reference is
streamed at most once per detection run, and only requested variants are kept
in memory.

```bash
gwas-build-agent detect /data/mystery_gwas.tsv \
  --infer-coordinates \
  --grch37-reference /refs/grch37_1kg_dbsnp151.txt.gz \
  --grch38-reference /refs/grch38_1kg_dbsnp151.txt.gz \
  --sample-size 1000 \
  --json
```

## Optional: build reusable SQLite indexes

```bash
mkdir -p ~/gwas-build-agent-data/references

gwas-build-agent build-reference \
  /path/to/grch37_variant_coordinates.tsv.gz \
  ~/gwas-build-agent-data/references/grch37.sqlite

gwas-build-agent build-reference \
  /path/to/grch38_variant_coordinates.tsv.gz \
  ~/gwas-build-agent-data/references/grch38.sqlite
```

SQLite indexes make repeated lookups faster. Index creation does not modify the
original reference. Generated indexes should be stored outside Git.

## Validation and errors

The resolver reports structured errors for missing/unreadable paths, invalid
SQLite databases, corrupt gzip streams, empty tables, unsupported formats, and
missing required columns. Malformed raw rows are skipped and counted; valid
rows continue to be processed.

## Recommended sources

Use reputable versioned human reference resources and record their provenance. Examples include dbSNP-derived rsID-coordinate tables or a documented HapMap3/reference set. Keep the exact source URL, release/build, download date and checksum in your research record.

This repository intentionally does not redistribute large reference datasets.
