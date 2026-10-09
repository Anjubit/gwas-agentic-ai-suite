# Scientific limitations

## Association and LD

- Clumps depend on the selected ancestry-matched reference panel and its overlap with the GWAS.
- PLINK clumping identifies approximately independent index signals; it is not statistical fine-mapping.
- Lead variants are not necessarily causal.
- Relaxed thresholds create exploratory loci and are labelled accordingly.

## Annotation and mapping

- VEP consequences are predictions/annotations and can differ by Ensembl release and transcript set.
- Positional overlap, nearest-gene and proximity evidence do not establish causality.
- A fixed genomic window does not capture long-range regulation.
- Effect/other alleles are not assumed to be REF/ALT.
- Cross-build processing is refused; v0.1 does not implement liftover.

## Prioritisation

- Evidence tiers reflect available evidence, not a calibrated biological probability.
- Tier precedence is transparent but remains a prioritisation policy requiring domain review.
- Literature, eQTL, pQTL, chromatin, pathway and network evidence are absent in v0.1.
- No replication or functional validation is performed.

## Validation status

Automated tests use synthetic/mocked data and small historical Project 4 outputs. A real ancestry-appropriate reference-panel run and a pinned local VEP run are still needed before substantive scientific use.

