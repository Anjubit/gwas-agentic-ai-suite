# Provenance

Run manifests are JSON and record:

- package version and UTC creation time;
- run identifier and command;
- complete configuration;
- input paths, byte sizes and SHA-256 checksums;
- PLINK reference metadata and BED/BIM/FAM checksums;
- genome builds for GWAS, LD panel, annotation and gene reference;
- PLINK/VEP versions and exact commands where executed;
- VEP backend, cache version and FASTA when available;
- clumping and significance thresholds;
- warnings and output paths.

Large references are not copied into results. Manifests identify them and checksum their files. Saved VEP output is treated as precomputed evidence and recorded as such; it is never represented as a newly executed VEP run.

