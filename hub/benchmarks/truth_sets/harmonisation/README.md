# Harmonisation truth-set registry

This registry separates executable, reference-backed regression cases from synthetic specifications. Synthetic cases test contracts and failure behavior; they are not biological validation. `REAL_REFERENCE_BACKED_REGRESSION` cases require the pinned GRCh37 FASTA, dbSNP VCF/index, and chain file and must verify the written TSV after reloading it.

Cases marked `DESIGNED_PENDING_REFERENCE` are intentionally not counted as passed scientific validation.
