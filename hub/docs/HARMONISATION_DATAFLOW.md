# Harmonisation data flow

## Authoritative implementation

The deterministic implementation remains `<REPO_ROOT>/harmoniser`. The integration package contains only a governed adapter. No LLM participates in schema mapping, reference checking, allele orientation, statistic transformation, dbSNP reconciliation, QC, or liftover.

## One-row trace

| Stage | Authoritative operation | Fields read | Fields changed or created |
|---|---|---|---|
| Input | `read_table` | Source columns as strings | None |
| Schema mapping | `resolve_mapping` | Header and mapping YAML | Logical-to-source column map |
| Local normalization | `harmonize_rows` | Mapped source fields and study config | `source_row_id`, original/canonical identifiers, CHR/POS, EA/OA, EAF, beta/OR/SE/Z/P, study fields |
| GWASLab construction | `Sumstats(...)` | Immutable `source_row_id` plus normalized scientific fields | GWASLab typed columns and initial `STATUS` |
| Basic checks | `basic_check()` | GWASLab state | Types, ordering and `STATUS`; row order may change |
| Reference classification | `check_ref(GRCh37 FASTA)` | CHR/POS/EA/NEA | Reference-orientation classification in `STATUS`; it does not correct allele-specific values |
| Scientific correction | `flip_allele_stats()` | Classified `STATUS`, EA/NEA, beta, OR, EAF and Z | Supported complement/swap operations and corresponding statistic transformations |
| State handoff | `map_corrected_state_by_row_id` | GWASLab corrected state | EA/OA, beta, OR, EAF, SE, Z, CHR, POS and post-flip status copied by immutable row ID |
| dbSNP reconciliation | `assign_rsid()` | Corrected coordinates/alleles and GRCh37 dbSNP | dbSNP result, match status, canonical rsID, source and backfill flag; original identifier retained |
| QC | `apply_qc` plus review policies | Corrected local dataframe | QC flags, exclusion reasons, filter decision and review buckets |
| Canonical output | `write_table` | Corrected/QC dataframe | Real compressed TSV artifact |
| Derived liftover | `liftover()` | Corrected GRCh37 GWASLab state and chain | GRCh38 CHR/POS/status mapped by `source_row_id`; alleles are not revalidated against GRCh38 |

## Immutable row identity

`source_row_id` is created before scientific transformation as a one-based ordinal (`row-000000000001`). It does not depend on SNP ID, coordinate, or alleles. Every GWASLab state transfer validates that both sides contain the same unique identities and then reorders GWASLab state to input order. Missing, duplicated, or unexpected identities fail closed.

The previous implementation copied statuses by dataframe position even though `basic_check()` sorts rows. It also used a mutable identifier/coordinate-derived key for later joins. Both behaviors are now covered by regression tests.

## Confirmed pre-correction defect

For GRCh37 row `1:226580387 T/G`, the pre-Phase-2B written output contained beta `-0.0220188750943` and EAF `0.832741`. `check_ref()` classified GWASLab status category 3, but no correction function was called. The corrected and reloaded artifact now contains `G/T`, beta `+0.0220188750943`, and EAF approximately `0.16725898`.

## Output limitations

- Canonical scientific validation in Phase 2B is GRCh37 only.
- Derived GRCh38 coordinates are not equivalent to GRCh38 allele/reference validation.
- REF/ALT remain missing because EA/OA order is not sufficient to establish genomic REF/ALT.
- Palindromic, duplicate, and multiallelic-style rows are excluded from the analysis-ready filtered artifact and routed to review.
- A calibrated beta/OR consistency tolerance remains unresolved.
