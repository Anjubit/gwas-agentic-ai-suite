# Scientific Basis and Related Tools

This project is intentionally a resolver/orchestration layer rather than a claim of a novel genome-build inference algorithm.

## GWAS Catalog and GWAS-SSF

The NHGRI-EBI GWAS Catalog provides standardized summary-statistics files and metadata. Its current tooling supports reading, formatting, validation and metadata generation for GWAS-SSF files.

- https://www.ebi.ac.uk/gwas/summary-statistics
- https://github.com/EBISPOT/gwas-sumstats-tools

## GWASLab

GWASLab provides broad summary-statistics QC/harmonisation functionality and supports genome-build inference using HapMap3 SNP coordinates.

- https://cloufield.github.io/gwaslab/
- https://cloufield.github.io/gwaslab/CLI/

## MungeSumstats

MungeSumstats is an established Bioconductor package for standardising GWAS summary statistics and includes reference-backed genome-build inference.

- https://bioconductor.org/packages/MungeSumstats/

## Intended contribution of this repository

The repository focuses on a small, auditable pre-harmonisation decision:

1. collect declared build evidence;
2. detect conflicts;
3. optionally infer from reference coordinates;
4. quantify evidence and confidence;
5. stop safely when unresolved;
6. produce machine-readable and human-readable reports for downstream workflows.
