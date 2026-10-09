# Methods

## Stage 1: explicit evidence

The resolver checks YAML metadata fields such as `genome_assembly`, then header/comments, then filename tokens. GRCh37 aliases include hg19/build37; GRCh38 aliases include hg38/build38. Other explicit numbered builds are reported as `OTHER`.

## Stage 2: reference-backed inference

When explicit evidence is absent or only weak filename evidence exists, the optional inference layer:

1. detects variant-ID, chromosome and position columns using common aliases;
2. draws a seeded random sample (reservoir sampling over all usable rows) of `sample_size` variants (default 10,000, seed 42; `--seed`), recorded with the seed, usable-row count, sampled chromosomes and a sample digest in `diagnostics.sampling`;
3. normalizes chromosome labels;
4. resolves each reference as a validated raw-table or SQLite provider;
5. looks up sampled rsIDs in both GRCh37 and GRCh38 resources;
6. counts exact `(chromosome, position)` matches for each build;
7. computes build-specific match rates and the margin between them;
8. applies conservative decision thresholds.

If rsIDs are unavailable, coordinate membership can be used, but this is less specific and confidence is capped at `MEDIUM`.

## Evaluability and match rates

For an rsID-bearing row, the variant is evaluable when the identifier is found
in at least one supplied build reference. GRCh37 and GRCh38 matches are counted
independently and require an exact normalized chromosome-position match for
that rsID. Diagnostics report identifiers found in each reference, in both,
and in either, exposing reference-coverage asymmetry.

For rows without identifiers, exact coordinate membership in at least one
reference makes the row evaluable. This less-specific mode is capped at
`MEDIUM` confidence.

Chromosomes `1` and `chr1` are normalized consistently. Human `X`, `Y`, and
`M/MT` aliases are also normalized. Raw malformed rows are skipped and counted.

## Raw-reference efficiency

The summary-statistics sample is collected first. Each raw reference is then
streamed once for that detection run. The provider retains only requested
identifier mappings and coordinate hits, so memory scales with the sample, not
with the reference size.

## Default thresholds

- minimum evaluable variants: 1,000
- high match rate: 0.95
- high margin: 0.20
- medium match rate: 0.70
- medium margin: 0.10

These are defaults for reproducible behavior, not universal biological constants. Benchmark and calibrate them for the target collection.

## Labels versus reference evidence

A metadata, header or filename build label is a claim. It is reported as `LOW` confidence with `requires_review: true` until coordinate validation against both reference builds confirms it; a confirmed label takes the confidence of the coordinate evidence. Inconclusive validation never falls back to trusting the label.

## Why no LLM decides the build

Genome build resolution is a reference-matching and provenance problem. A language model could produce plausible but unsupported answers. The package therefore uses deterministic code for the scientific decision. An external AI system may call the package as a tool, but it must not override its classification without new evidence.

## Result cache

With `--cache-dir` (or `$GWAS_BUILD_AGENT_CACHE_DIR`), coordinate-inference results are cached under a key built from the SHA256 of the summary file and of both references, the full inference configuration (seed, sample size, thresholds) and the package version. `diagnostics.cache` records the hit or miss, the key and the checksums. A change to any input byte, reference byte or setting is a cache miss.

## Position index

`gwas-build-agent build-position-index <table> <out.gbaidx>` builds a one-off index from a raw reference table. It stores sorted rsID numbers with packed `chromosome_code << 32 | position` coordinates and a sorted unique coordinate array, and the header records the source table's SHA256 and row counts. Lookups memory-map the arrays and use binary search. Rows are parsed and normalised by the same code as streaming, so identifiers, coordinate hits and malformed-row counts are identical. Pass the `.gbaidx` file wherever a reference path is accepted.
