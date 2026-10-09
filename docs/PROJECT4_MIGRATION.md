# Project 4 migration

## Historical implementation

Project 4 performed PLINK 1.9 clumping with `p1=1e-4`, `p2=0.01`, `r2=0.2`, and `kb=250`, yielding 15 exploratory clumps. Separate scripts submitted rsIDs to the current Ensembl VEP REST API and searched genes within +/-250 kb. The input was declared GRCh36/hg18 while retained VEP responses reported GRCh38.

## Preserved behaviour

- PLINK 1.9 is the initial clumping backend.
- PLINK clump parsing and member preservation.
- Explicit exploratory threshold support.
- VEP response normalisation.
- Interval overlap and distance calculations.
- Configurable 250 kb default for historical comparison.
- TSV/JSON provenance-oriented outputs.

## Corrected behaviour

- The 15 historical loci are always labelled `exploratory`.
- GWAS and LD reference builds must match.
- GWAS and annotation builds must match.
- Gene-reference build must be explicit and matching.
- No rsID-based movement between GRCh36 and GRCh38 is treated as validated liftover.
- VEP upstream/downstream consequences are not treated as direct overlap.
- Effect/other alleles are not assumed to be REF/ALT.
- The proximity window and all thresholds are recorded.

## Deprecated behaviour

- Hard-coded Project 4 paths.
- Hidden use of Project 4 genotypes as an LD reference.
- Duplicate 100 kb and 250 kb mapping paths.
- Live unpinned REST annotation as the primary reproducible route.
- Describing exploratory clumps as significant.
- Treating an LLM-generated interpretation as authoritative scientific output.

## Regression evidence

Small fixtures retain the 15 historical clump records, a trimmed saved VEP response and selected gene intervals. Tests verify the clump count, exploratory labels, valid historical distance calculations and deterministic rejection of the GRCh36/GRCh38 mismatch. The full HapMap data are not copied.

