Part of gwas-agentic-ai-suite; see root README.

# MungeSumstats baseline

A conventional comparison baseline: the Howard 2019 test extract was processed with
MungeSumstats 1.10.1 (R 4.3.2, Bioconductor 3.18) and the result compared with the
harmoniser's analysis-ready output (H2).

These files are copies of the hub's `v1.0-thesis` tree (hub commit
`117be9785afdd4019e89cf12a8d0713f8664f4f5`), kept at the same relative paths so the
links in the comparison record work:

| File | Hub source |
|---|---|
| `scripts/baselines/run_mungesumstats_howard.R` | same path under `hub/` |
| `scripts/baselines/run_mungesumstats_howard_c.R` | same path under `hub/` |
| `scripts/baselines/compare_mungesumstats_howard.py` | same path under `hub/` |
| `docs/validation/MUNGESUMSTATS_COMPARISON.md` | same path under `hub/` |
| `docs/validation/mungesumstats-r-packages.lock.tsv` | same path under `hub/` (exact R package versions) |

The only change from the hub tag is that the scripts read the Howard input from
`GWAS_BUILD_HOWARD_INPUT` (and the harmoniser output directory from `GWAS_MSS_OURS_DIR`)
instead of a fixed local path; they stop with an error if the variable is unset.

No outputs are included. The Howard input is not redistributed (see `docs/DATA.md`).
Generated outputs go to `results/baselines/`, which is ignored by Git.
