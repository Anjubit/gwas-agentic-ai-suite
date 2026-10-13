# Limitations

These limits come from the validation records and design documents in `hub/docs/` and the
tool folders. They apply to the `v1.0-thesis` code in this repository.

## Scope of the evidence

- **Small, single-chromosome extracts.** Real-data validation used 10,000-row
  chromosome-1 extracts (Howard 2019, GCST90270927, GCST003766). Genome-wide behaviour,
  runtime and memory are not validated.
- **Software accuracy, not biology.** The accuracy checks compare outputs with their own
  inputs and the GRCh37 reference. They do not show that any association, locus or gene is
  biologically real.
- **Few studies, one ancestry.** The post-GWAS LD panel is 1000 Genomes EUR, chromosome 1 only.

## Build resolution

- Thresholds (decision DL-001) are registered defaults and are **not scientifically
  calibrated**; DL-001, DL-003 and DL-005 thresholds are marked "to confirm with supervisor".
- A correct GRCh38 file can only reach MEDIUM confidence with the registered GRCh38 table
  (coverage asymmetry), so GRCh38 inputs always go to human review.
- GRCh36 was not in the frozen test set (no verified-truth file). After the freeze, a
  GRCh36 file was handled as unsupported and stopped ([POST_FREEZE.md](POST_FREEZE.md)).
- The reference tables are checksummed but not independently curated.
- GRCh38 harmoniser references have no recorded checksums: they were not used in any
  validated run. The local GRCh38 dbSNP download failed (990-byte NCBI error page);
  re-download before GRCh38 harmonisation.

## Harmonisation

- Canonical output is GRCh37 only. Derived GRCh38 coordinates are not revalidated against
  a GRCh38 reference and must not be treated as GRCh38 harmonisation.
- Strand-complement and swap+complement rows were validated on synthetic data only.
- Palindromic variants are quarantined (EAF rule off), which removed 87 genome-wide
  significant Howard variants from H2; an ancestry-aware allele-frequency policy is not in place.
- **Indels:** I/D-coded indels are excluded; sequence indels were not exercised by the
  validation extracts and abort genome-wide runs at `v1.0-thesis` (fixed only on a
  post-freeze branch).
- Floating-point values are written with 12 significant digits, and GWASLab stores EAF as
  float32 (differences up to about 4e-8).
- Rows that GWASLab silently drops (p > 1, missing SE) made the harmoniser abort in a
  synthetic run instead of being excluded row by row.

## Post-GWAS

- Clumping depends on an ancestry-matched LD reference; the validated configuration is
  `positional_only` (VEP **not run**).
- Gene ranking is transparent prioritisation by evidence tiers, not a causal probability.
- Real-data post-GWAS (Howard) clumping returned validation status FAILED for lead
  independence (long-range LD). This was detected and reported, not corrected
  ([VALIDATION.md](VALIDATION.md#post-gwas-positional-howard)).
- MAGMA, LDSC, TWAS, colocalisation, fine-mapping, Mendelian randomisation and PRS are out of scope.

## Literature

- Retrieval is validated for provenance and citation identifiers. A valid PMID does not
  mean the cited paper supports the claim; relevance, recall and claim faithfulness are
  not evaluated.
- Live retrieval was exercised only with synthetic gene names.

## Supervisor and models

- Model decisions were benchmarked at 12 frozen checkpoints with fixture tools (B1); this
  says nothing about scientific correctness.
- The Ollama provider is experimental; no model is selected as default.
- No Critic agent, Nextflow workflow or PBS/HPC submitter is integrated.

## Repository-level

- The tool folders are not separate Git checkouts, so the hub's runtime tool-pin check
  reports `matches_pin: false`, and the pin-identity tests skip in this layout (see
  [GETTING_STARTED](GETTING_STARTED.md#5-tests)).
- Run provenance completeness was assessed as PARTIAL in the Howard run-e audit (no
  manual-intervention ledger; some reference identities marked `MANUAL_PIN_RECOMMENDED`).
- No licence has been chosen yet.
