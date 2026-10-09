# Local Controlled Validation

Run readiness first:

```bash
PYTHONPATH=src python scripts/readiness_check_profiled.py \
  --profile canonical-grch37-derived-grch38 \
  --reference-bundle reference_bundles/reference-bundle.local.yaml \
  --output-dir /tmp/gwas-readiness
```

Then run the controlled example:

```bash
PYTHONPATH=src python scripts/harmonize_gwas.py \
  --input examples/gwas_dbsnp_backfill_focus.tsv \
  --mapping configs/validation/local_glaucoma_mtag_mapping.yaml \
  --study-config configs/validation/local_glaucoma_mtag_study.runtime.yaml \
  --qc-profile configs/default_qc_profile.yaml \
  --reference-bundle reference_bundles/reference-bundle.local.yaml \
  --outdir /tmp/gwas-harmonization-controlled \
  --output-prefix controlled-canonical-grch37 \
  --controlled-validation-assume-grch37
```

Expected scientific counts are documented in `USER_GUIDE.md`.
