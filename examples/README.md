# Examples

Start with a harmonised summary-statistics file whose genome build is known. Keep large GWAS, LD panels, VEP caches and gene references outside Git.

```bash
gwas-postgwas inspect /data/study.tsv.gz --genome-build GRCh37
gwas-postgwas run /data/study.tsv.gz --config configs/example.yaml --output results/study
```

The test suite contains small offline examples of every structured format.

