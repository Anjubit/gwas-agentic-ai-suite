# Validation and Benchmarking

A passing unit test suite proves implementation consistency, not universal biological accuracy. Validate the agent on real data.

## Minimum validation design

Create a truth set with independently known genome assemblies:

- GWAS Catalog files with declared `genome_assembly` metadata;
- GRCh37 and GRCh38 examples across different file naming conventions;
- Build36/other builds;
- files with build labels removed to force coordinate inference;
- deliberately conflicting metadata/filename cases;
- files with and without rsIDs;
- gzip and uncompressed files.

## Metrics

Report at least:

- evaluable files;
- correct GRCh37 calls;
- correct GRCh38 calls;
- incorrect calls;
- ambiguous calls;
- unknown calls;
- sensitivity by build;
- error rate among confident calls;
- number of variants evaluated per file;
- runtime per file.

Do not count records without independent truth as incorrect; mark them not evaluable.

## External comparators

Where feasible, compare the native result with:

- official GWAS Catalog metadata;
- MungeSumstats build inference;
- GWASLab build inference.

Disagreements should be investigated rather than automatically assigning one tool as correct.

## Recommended progression

10 known files -> 100 -> 1,000 -> intended full collection.

For large-scale benchmarking, use batch mode and archive the JSON/TSV/HTML outputs plus tool/reference versions.

## Local GWAS Catalog benchmark command

If you have a local GWAS Catalog-style directory containing matching `*.tsv.gz` and `*-meta.yaml` files, run:

```bash
gwas-build-agent benchmark-catalog /path/to/gwas_catalog \
  --output results/catalog_declared
```

To test reference-backed inference rather than simply reading the declared metadata, withhold metadata from the detector:

```bash
gwas-build-agent benchmark-catalog /path/to/gwas_catalog \
  --force-inference \
  --grch37-reference refs/grch37.sqlite \
  --grch38-reference refs/grch38.sqlite \
  --output results/catalog_inference
```

The metadata `genome_assembly` is then used only as the expected answer for evaluation.

## Real GRCh37 validation — 2026-08-28

A renamed local copy of `GCST90016564_buildGRCh37.tsv` was tested as
`mystery_gwas.tsv` so metadata, header, and filename did not disclose the
known build. Local 1KG/dbSNP151 GRCh37 and GRCh38 `.txt.gz` mappings were used
directly through the raw-table provider.

The required 1,000-variant command completed without exception in 430.72
seconds and returned `UNKNOWN`:

- variants sampled: 1,000
- variants evaluable: 958
- GRCh37 exact matches: 931
- GRCh38 exact matches: 22
- GRCh37 match rate: 0.971816
- GRCh38 match rate: 0.022965
- match-rate margin: 0.948852
- warnings: 2,556,978 unusable/malformed GRCh38 reference rows ignored; only
  958 evaluable variants versus the required 1,000

The result remained `UNKNOWN` because the configured minimum was 1,000
evaluable variants. This is a conservative threshold outcome, not a reference
loading failure.

A follow-up used 2,000 sampled variants while retaining the same minimum of
1,000 evaluable variants. It completed in 429.07 seconds and returned:

- status: `BUILD_INFERRED`
- genome build: `GRCh37`
- confidence: `HIGH`
- method: `coordinate_concordance`
- variants sampled: 2,000
- variants evaluable: 1,946
- GRCh37 exact matches: 1,911
- GRCh38 exact matches: 22
- GRCh37 match rate: 0.982014
- GRCh38 match rate: 0.011305
- match-rate margin: 0.970709

The GRCh38 mapping contained 2,556,978 rows without a usable rsID or valid
supported coordinate representation; these were ignored and reported. A
spot-check found blank rsID fields among these rows. The summary-statistics
sample itself had zero malformed rows.

This validates the direct raw-reference path for one known GRCh37 dataset. It
does not establish broad accuracy.

## Real-world GRCh38 validation — 2026-08-28

GWAS Catalog accession `GCST90429846` was selected from the local GWAS Catalog
collection. Its associated sidecar:

```text
<GWASAGENT_PROTOTYPE_ROOT>/data/gwas_catalog/GCST90429846/
  GCST90429846.h.tsv.gz-meta.yaml
```

independently declares `genome_assembly: GRCh38`, `gwas_id: GCST90429846`,
and `data_file_name: GCST90429846.h.tsv.gz`. Its declared MD5,
`cc986b8527aaa62e5f7f6218485e2bb3`, exactly matched the data file.

The data were copied without content changes to:

```text
<BUILD_TEST_DATA_DIR>/grch38/mystery_dataset.tsv.gz
```

The blinded copy retained the same MD5. No metadata was supplied during
detection, and the basename and header contained no build declaration. The
explicit-only detector therefore returned `UNKNOWN` with method `none`.

The exact inference command was:

```bash
/usr/bin/time -p <REPO_ROOT>/build-resolver/.venv/bin/gwas-build-agent detect \
  <BUILD_TEST_DATA_DIR>/grch38/mystery_dataset.tsv.gz \
  --infer-coordinates \
  --grch37-reference ${GWAS_BUILD_REFERENCE_ROOT}/grch37_1kg_dbsnp151.txt.gz \
  --grch38-reference ${GWAS_BUILD_REFERENCE_ROOT}/grch38_1kg_dbsnp151.txt.gz \
  --sample-size 2000 \
  --json
```

Result:

- status: `BUILD_INFERRED`
- genome build: `GRCh38`
- confidence: `HIGH`
- method: `coordinate_concordance`
- variants sampled: 2,000
- variants evaluable: 2,000
- unique variant IDs requested: 1,998
- GRCh37 exact matches: 0
- GRCh38 exact matches: 1,838
- GRCh37 match rate: 0.000000
- GRCh38 match rate: 0.919000
- match-rate margin: 0.919000
- runtime: 443.82 seconds
- warning: 2,556,978 unusable/malformed GRCh38 reference rows were ignored

The detected identifier column was `rsid`. The official GRCh38 truth and the
independent reference-backed prediction agreed. Existing minimum evaluable,
match-rate, and margin thresholds were unchanged.

This is one successful real GRCh38 validation and must not be interpreted as
general GRCh38 accuracy. Broader validation across traits, ancestries, file
schemas, and reference resources remains necessary.
