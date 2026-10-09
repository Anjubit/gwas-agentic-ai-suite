# Limitations

- No method can infer a genome build reliably when the file contains too little identifying information or too few reference-overlapping variants.
- Reference-backed inference depends on the quality, coverage and version of the supplied reference resources.
- Coordinate-only inference without rsIDs is less specific.
- The parser targets common tabular human SNP summary statistics; non-SNP GWAS and unusual proprietary/binary formats may require adapters.
- The package does not perform liftover, allele flipping, strand harmonisation, or full summary-statistics standardisation. Those are downstream tasks.
- `OTHER` does not identify the exact unsupported build beyond explicit evidence captured in the evidence record.
- Default confidence thresholds require empirical calibration for the intended dataset collection.
- Direct streaming of very large compressed raw references is memory-efficient
  but can take several minutes per run. Optional SQLite indexes are preferable
  for repeated analyses.
