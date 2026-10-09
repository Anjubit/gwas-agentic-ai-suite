# Status and Limitations

## Ready now

- profile-aware reference checks
- deterministic build preflight
- GRCh37-only safe gate for the current runner
- one-command wrapper around the existing runner
- report generation wrapper
- structured status/manifest
- PBS job-spec/submission scaffolding
- bounded artifact transfer
- unit tests for new infrastructure
- reference-backed regression test for existing 5-row behavior

## Scientific engine dependency

The actual FASTA/dbSNP/QC/liftover science remains in the collaborator's `run_canonical_grch37.py` and imported modules. This package intentionally does not recreate or replace it.

## Not production-approved scientifically

- native GRCh38 source harmonization
- automatic unknown-build execution
- allele/effect flipping propagation
- ancestry-aware palindromic SNP resolution
- full indel/multiallelic normalization
- 10M-row scalability claim
- agent/MCP autonomous execution

Use these only after explicit validation and scientific approval.
