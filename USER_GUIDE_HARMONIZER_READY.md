# User Guide — GWAS Harmonizer Ready

## 1. What this package does

The package wraps the existing deterministic GWAS harmonization workflow. It does not ask an LLM to make scientific allele or QC decisions.

Main flow:

```text
GWAS summary statistics
        |
        v
preflight: input + build + references
        |
        v
existing run_canonical_grch37.py
        |
        +--> GRCh37 FASTA check
        +--> GRCh37 dbSNP confirmation/backfill
        +--> deterministic QC/review buckets
        +--> canonical GRCh37 output
        +--> GRCh37 -> GRCh38 liftover
        |
        v
report statistics + plots + HTML
        |
        v
status.json + run_manifest.json + artifacts
```

## 2. Supported input build

Automatic execution currently requires **GRCh37/hg19** input.

The build resolver checks, in order:

1. study metadata
2. trusted header/comments
3. filename tokens
4. coordinate/reference inference is reserved for a later validated extension; this ready bundle does not guess from coordinates

If the result is `UNKNOWN`, `AMBIGUOUS`, `CONFLICT`, or `GRCh38`, the wrapper stops instead of silently treating the file as GRCh37.

For the existing controlled 5-row example only, the wrapper supports:

```bash
--controlled-validation-assume-grch37
```

Do not use that override for an unknown real GWAS.

## 3. Reference files

For the current canonical workflow you need:

- GRCh37 FASTA
- GRCh37 FASTA `.fai`
- GRCh37 dbSNP VCF/GZ
- GRCh37 dbSNP `.tbi`
- `hg19ToHg38.over.chain.gz`

The GRCh37 AF file, native GRCh38 FASTA/dbSNP/AF, reverse chain, and CrossMap are not required by this specific runner profile.

## 4. One-command local run

From the collaborator repository root:

```bash
PYTHONPATH=src python scripts/harmonize_gwas.py \
  --input examples/gwas_dbsnp_backfill_focus.tsv \
  --mapping configs/validation/local_glaucoma_mtag_mapping.yaml \
  --study-config configs/validation/local_glaucoma_mtag_study.runtime.yaml \
  --qc-profile configs/default_qc_profile.yaml \
  --reference-bundle reference_bundles/reference-bundle.anju.yaml \
  --outdir ~/gwas-harmonization-runs/small-validation \
  --output-prefix small-validation \
  --controlled-validation-assume-grch37
```

The wrapper runs preflight, the existing scientific runner, report-statistics/plots, and HTML assembly. It also writes `status.json` and `run_manifest.json`.

## 5. Expected controlled validation

The known 5-row example should reproduce:

- input rows: 5
- dbSNP confirmed: 1
- dbSNP backfilled: 2
- dbSNP mismatch: 1
- dbSNP no-match: 1
- canonical QC passed: 3
- canonical QC excluded: 2
- liftover unmapped: 1
- derived filtered rows: 2

## 6. Automated regression test

```bash
pytest \
  --reference-bundle reference_bundles/reference-bundle.anju.yaml \
  -m reference_integration \
  tests/test_canonical_backfill_regression.py -v
```

A normal unit-only test run is:

```bash
pytest -m 'not reference_integration' -v
```

## 7. Real datasets

Before running a real GWAS, confirm:

- source genome build
- chromosome column
- position column
- rsID column if available
- effect/non-effect allele definitions
- beta/OR meaning
- SE and p-value columns
- sample size field
- study ancestry

Do not use the controlled GRCh37 assumption flag on real data.

## 8. Large datasets

Start by benchmarking on a subset. Recommended progression:

```text
10k variants -> 100k -> 1M -> full dataset
```

The current runner loads the dataset into pandas/GWASLab memory and makes multiple dataframe copies. For ~1M+ variants, use HPC first and measure peak memory. For ~10M variants, do not assume a monolithic local run is safe.

## 9. Output locations

Keep large GWAS/reference files on HPC. Copy only summaries/reports to the Mac by default.

Recommended Mac run registry:

```text
~/gwas-harmonization-runs/<run_id>/
```

See `docs/HPC_GUIDE.md` for PBS and transfer commands.

## 10. What is not yet scientifically approved

This wrapper intentionally does not alter:

- allele swapping/complementing in emitted outputs
- beta sign flipping
- OR inversion
- EAF -> 1-EAF flipping
- automatic palindromic resolution
- ancestry-based AF correction
- indel left-normalization/decomposition
- duplicate retention policy

Those require controlled fixtures, regression protection, and supervisor approval before changing scientific outputs.
