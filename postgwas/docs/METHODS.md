# Methods

## Design boundary

All schema checks, build comparisons, clumping, annotation parsing, positional calculations and evidence ranking are deterministic. No LLM performs a genetic or numerical operation.

## Input validation

The input reader supports plain or gzip-compressed delimited summary statistics. Column names are mapped through explicit aliases or a user-supplied map. Each row must provide chromosome, positive 1-based position, non-empty variant identifier, effect allele, other allele and a finite p-value in `[0,1]`. Duplicate variant identifiers fail validation because they are ambiguous as PLINK clump keys.

Genome build is declared by the user/configuration and normalised to GRCh36, GRCh37 or GRCh38. It is not inferred from the filename.

## LD clumping

Version 0.1 calls PLINK 1.9 through a backend interface. A future PLINK 2 backend can implement the same command/execution contract without changing the public API.

The package writes a canonical `SNP/CHR/BP/P` clump input, invokes PLINK with `--bfile`, and records `p1`, `p2`, `r2`, `kb`, executable version, exact command and explicit panel metadata. It will not use Project 4 genotypes as a hidden fallback.

The GWAS and LD panel builds must match. Panel ancestry is declared, never inferred. Clump members are parsed from PLINK `SP2`; the lead is included exactly once in the structured locus membership.

## Locus labels

Labels use the lead p-value and separately configured genome-wide and suggestive thresholds. Values above the suggestive threshold are `exploratory`, even when they were admitted by a relaxed `p1`. This prevents Project 4’s `p1=1e-4` exploration from being described as significant.

## VEP annotation

The preferred backend calls local Ensembl VEP in offline/cache mode. It records executable version, assembly, cache version, FASTA, command and UTC time. Saved VEP JSON/JSONL may be parsed for reproducible downstream work.

Local VCF construction requires explicit REF and ALT. Effect and other alleles are not assumed to be reference and alternate alleles. The package stops when the GWAS build and VEP build differ.

Protein-altering evidence currently recognises a versioned set of Sequence Ontology consequence terms: transcript ablation, essential splice acceptor/donor, stop gained/lost, frameshift, start lost, in-frame insertion/deletion, missense and protein-altering variant. Other transcript-overlapping consequences support overlap but not Tier 1. Upstream/downstream/intergenic consequences are not misclassified as overlap.

## Variant-to-gene mapping

VEP transcript records provide coding and direct-overlap evidence. A build-matched local gene interval table provides overlap, nearest and proximity evidence. Distance is zero inside the gene interval; otherwise it is the distance to the closest gene boundary. Nearest ties are retained. Proximity excludes direct overlaps and uses a configurable maximum distance.

## Evidence-tier prioritisation

The strongest evidence observed for each gene determines its tier:

1. coding/protein-altering VEP consequence;
2. direct overlap;
3. nearest gene;
4. proximity only.

Within a tier, ordering uses more independent loci, lower strongest lead p-value, shorter minimum distance and stable gene identifier. This is an evidence-ranking policy, not a probability model. Every evidence row is retained.

> Gene prioritisation ranks candidate genes by available evidence. It does not establish that a gene is causal.

