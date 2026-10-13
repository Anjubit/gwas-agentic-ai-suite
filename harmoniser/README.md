Part of gwas-agentic-ai-suite; see root README.

# GWAS Harmonization

Python-first workflow for normalizing, harmonizing, QC-reviewing, and reporting public human GWAS summary statistics.

Current validation state:

- Status: active
- Validation tier: T2 Internal Validation
- Canonical build: GRCh37
- Derived build: GRCh38
- Current hold: further full-scale validation is paused until the workflow is moved to a PBS/HPC execution path

The repository contains the pipeline code, configuration templates, validation record, and small examples. Large reference files and large run outputs should live outside git.

## What Is In This Repo

- `scripts/`: current executable workflow helpers
- `src/gwas_pipeline/`: helper package used by the current runner
- `configs/`: QC profile plus example/validation mapping and study configs. Every mapping must declare `pvalue_scale: raw | neglog10`; values that contradict it stop the run with `<prefix>.escalation.json` (exit code 3). Non-integer positions are never rounded: they are excluded as `non_integer_position`, and the source text is kept in `original_position`.
- `reference_bundles/`: local/template reference bundle manifests
- `docs/`: skill, history, and validation records
- `examples/`: small test/example inputs only
- `tests/`: placeholder for package tests

## Standard Workflow

Run from the repository root after installing dependencies.

```bash
python scripts/readiness_check.py \
  --reference-bundle reference_bundles/reference-bundle.local.yaml \
  --output-dir /path/to/fresh-output-root
```

```bash
PYTHONPATH=src python scripts/run_canonical_grch37.py \
  --input /path/to/input.tsv.gz \
  --mapping configs/validation/local_glaucoma_mtag_mapping.yaml \
  --study-config configs/validation/local_glaucoma_mtag_study.runtime.yaml \
  --qc-profile configs/default_qc_profile.yaml \
  --reference-bundle reference_bundles/reference-bundle.local.yaml \
  --legacy-root src \
  --outdir /path/to/fresh-output-root \
  --output-prefix <run-prefix>-canonical-grch37
```

```bash
python scripts/generate_report_stats_plots.py \
  --filtered-tsv /path/to/fresh-output-root/<run-prefix>-canonical-grch37.filtered.tsv.gz \
  --metadata-yaml /path/to/fresh-output-root/<run-prefix>-canonical-grch37.metadata.yaml
```

```bash
python scripts/assemble_html_report.py \
  --report-stats-json /path/to/fresh-output-root/<run-prefix>-canonical-grch37.report_stats.json \
  --metadata-yaml /path/to/fresh-output-root/<run-prefix>-canonical-grch37.metadata.yaml
```

## Repository Policy

Commit:

- source code
- docs
- small examples
- config templates
- reference manifests
- validation records

Do not commit:

- FASTA/VCF/reference data
- `.tsv.gz` GWAS inputs larger than tiny examples
- run output folders
- virtual environments
- local absolute-path reference bundles unless intentionally sanitized

## Large Assets

Reference files are shared separately. See `REFERENCE_SHARING.md`.

## Next Project Step

The next technical milestone is an HPC/PBS execution wrapper around this package. The full realistic glaucoma file should then be validated with the current dbSNP-enabled path on HPC before claiming a higher validation tier.
