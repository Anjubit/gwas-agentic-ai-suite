Part of gwas-agentic-ai-suite; see root README.

# GWAS Post-GWAS

`gwas-postgwas` is a deterministic Python package for turning harmonised GWAS summary statistics into LD-defined loci, build-matched variant annotations, positional gene evidence, and a transparent candidate-gene ranking.

It is research software. It does not identify causal variants or causal genes, and it does not use an LLM to perform statistical genetics.

> Gene prioritisation ranks candidate genes by available evidence. It does not establish that a gene is causal.

## What post-GWAS analysis means here

A GWAS reports associations between variants and a trait. Post-GWAS analysis organises those associations into loci and adds evidence that may help select candidates for further study.

- **LD clumping** groups associated variants using linkage disequilibrium from an external genotype reference panel.
- A **lead SNP** is the most strongly associated index variant selected for a clump. It is not automatically causal.
- **Variant-to-gene mapping** records whether an annotated variant affects a coding transcript, overlaps a gene, is nearest to a gene, or lies within a configured distance.
- **Gene prioritisation** orders candidates using explicit evidence tiers. Nearest and proximal genes are hypotheses for follow-up, not proven causal genes.

## Version 0.1 scope

The implemented workflow is:

```text
harmonised summary statistics
  -> canonical schema validation
  -> PLINK 1.9 LD clumping
  -> explicit locus classification
  -> local Ensembl VEP or precomputed VEP JSON
  -> overlap / nearest / proximity mapping
  -> deterministic evidence tiers
  -> TSV, JSON, Markdown report, and provenance manifests
```

Not included: MAGMA, fine-mapping, SuSiE, colocalisation, QTL integration, pathway analysis, PubMed/RAG, LLM interpretation, liftover, or autonomous agents.

## Requirements

- Python 3.11 or newer
- PyYAML
- PLINK 1.9 on `PATH`, or an explicit executable path
- An external PLINK BED/BIM/FAM LD reference panel
- Explicit reference metadata: genome build, ancestry, source and identifier
- For annotation, either:
  - a local Ensembl VEP installation/cache and build-matched FASTA, or
  - saved build-matched VEP JSON/JSONL
- A build-matched gene interval TSV for nearest/proximity mapping

The package never infers ancestry. It does not infer a reference build from its filename. Summary statistics, LD reference, VEP output and gene reference must declare the same genome build.

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
gwas-postgwas --version
```

## Required summary-statistics fields

Common aliases are recognised for:

- chromosome
- 1-based genomic position
- variant identifier/rsID
- effect allele
- other allele
- p-value

The genome build is supplied explicitly. Optional `reference_allele` and `alternate_allele` columns are required to construct local VEP VCF input; effect/other alleles are never silently treated as REF/ALT.

```bash
gwas-postgwas inspect study.tsv.gz --genome-build GRCh37
```

## LD clumping

```bash
gwas-postgwas clump study.tsv.gz \
  --genome-build GRCh37 \
  --reference /references/1kg_eur_grch37 \
  --reference-genome-build GRCh37 \
  --reference-ancestry EUR \
  --reference-source '1000 Genomes Phase 3' \
  --reference-id 1KG-P3-EUR-GRCh37 \
  --p1 5e-8 --p2 1e-5 --r2 0.1 --kb 250 \
  --output results/clumps
```

PLINK files `/references/1kg_eur_grch37.bed`, `.bim`, and `.fam` must exist. Parameters, panel metadata, PLINK version and the exact command are written to provenance.

Loci are labelled from their lead p-value:

- `genome_wide_significant`: at or below the configured genome-wide threshold
- `suggestive`: above genome-wide but at or below the configured suggestive threshold
- `exploratory`: above the suggestive threshold

Using a relaxed clump `p1` does not cause exploratory loci to be called significant.

## Variant annotation and gene mapping

Local VEP is the preferred reproducible backend. The Python API provides `LocalVEPBackend`, records the exact command/version/cache/build/FASTA, and refuses a GWAS/VEP build mismatch. Normal tests use saved JSON and do not access the internet.

Map a saved local VEP result:

```bash
gwas-postgwas map-genes results/clumps/loci.tsv \
  --annotations results/vep/vep_output.json \
  --genome-build GRCh37 \
  --annotation-build GRCh37 \
  --gene-reference references/genes_grch37.tsv \
  --gene-reference-build GRCh37 \
  --proximity-window 250000 \
  --output results/genes
```

The gene reference schema is:

```text
gene_id  gene_symbol  chromosome  start  end
```

Coordinates must be 1-based and build matched. Proximity is configurable and never presented as causality.

## Gene prioritisation

```bash
gwas-postgwas prioritise results/genes/gene_evidence.tsv \
  --output results/prioritisation
```

Evidence precedence is:

1. coding/protein-altering VEP consequence
2. direct gene overlap
3. nearest-gene evidence
4. proximity-only evidence

Within a tier, ties are resolved deterministically by supporting independent loci, strongest lead p-value, shortest distance and stable gene identifier. All source evidence remains in `gene_evidence.tsv`.

## Complete configured run

Edit `configs/example.yaml`, then run:

```bash
gwas-postgwas run study.tsv.gz \
  --config configs/example.yaml \
  --output results/study_run
```

Outputs include:

```text
results/study_run/
├── result.json
├── run_manifest.json
├── report.md
├── clumping/
│   ├── loci.tsv
│   ├── plink_clump_input.tsv
│   ├── plink_clump.clumped
│   └── clump_manifest.json
├── mapping/
│   ├── gene_evidence.tsv
│   └── mapping_manifest.json
└── prioritisation/
    └── gene_prioritisation.tsv
```

Commands refuse to write into a non-empty output directory, preventing accidental replacement of existing results.

## Testing

```bash
python -m pytest -q
```

The suite uses synthetic data, mocked PLINK execution and small Project 4 regression fixtures. It does not require internet access, PLINK, VEP, HapMap genotypes or large reference panels.

## Scientific limitations

- Clumping is sensitive to ancestry, reference-panel composition, build, variant overlap and parameters.
- An LD lead variant is not necessarily causal.
- VEP consequences are annotations, not proof of phenotypic mechanism.
- Nearest/proximal genes are not necessarily causal genes.
- The evidence tiers are a transparent prioritisation policy, not causal probabilities.
- GRCh36/hg18 Project 4 annotation is retained only as a historical mismatch regression test.
- Real reference-panel and local VEP validation remains necessary before scientific use.

See [Methods](docs/METHODS.md), [Provenance](docs/PROVENANCE.md), [Scientific limitations](docs/SCIENTIFIC_LIMITATIONS.md), and [Project 4 migration](docs/PROJECT4_MIGRATION.md).
