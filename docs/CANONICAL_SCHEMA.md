# Canonical Summary-Statistics Schema v1

## Semantics

`CanonicalSumstatsV1` is a dataset manifest pointing to a checksummed table whose rows conform to `CanonicalSumstatsRecordV1`. Large dataframes are not embedded in orchestration state.

`effect_allele` is the allele to which beta, odds ratio, and effect-allele frequency apply. `other_allele` is the comparison allele. `reference_allele` and `alternate_allele` are genomic reference-assembly alleles established by validated reference lookup. EA/OA must never be copied into REF/ALT merely because their strings fit. Any relationship among these four fields is an observed, provenance-bearing harmonisation result.

Genome build is required and accepts only `GRCh36`, `GRCh37`, or `GRCh38`. There is no UNKNOWN enum member. Unknown, ambiguous, conflicting, and unsupported states belong in `BuildResolutionV1` and must be stopped or reviewed before a canonical scientific dataset is emitted. GRCh36 is representable for historical inputs but is not currently allowed to proceed.

## Row fields

| Field | Required | Type/valid values | Scientific meaning |
|---|---:|---|---|
| `schema_version` | yes | `canonical_sumstats_record.v1` | Contract identity |
| `row_id` | yes | non-empty string | Immutable join key across every transformation |
| `variant_id`, `rsid` | no | string; rsID must match `rs[0-9]+` | Source/canonical identifiers; neither substitutes for coordinates/alleles |
| `chromosome`, `position` | yes | 1-22/X/Y/MT; integer >=1 | Position on explicit `genome_build`; never rounded. The harmoniser keeps the source text as `original_position` and excludes non-integers as `non_integer_position` |
| `effect_allele`, `other_allele` | conditional pair | strings | Association orientation |
| `reference_allele`, `alternate_allele` | conditional pair | strings | Assembly reference orientation |
| `beta`, `standard_error`, `odds_ratio` | no | finite numeric; SE and OR >0 | Association effect fields |
| `effect_allele_frequency` | no | 0..1 | Frequency of effect allele, not ALT frequency unless verified |
| `p_value` | no | 0..1 | Association p-value; zero is permitted for underflow-preserving inputs. The source scale is declared in the mapping (`pvalue_scale: raw | neglog10`), and values contradicting it escalate the run |
| `sample_size` | no | >0 | Effective or total N as declared by source; metadata must clarify interpretation |
| `genome_build` | yes | supported enum | Assembly for coordinates and REF/ALT |
| `harmonisation_status` | yes | PENDING/INCLUDED/EXCLUDED/HUMAN_REVIEW | Row disposition |
| `exclusion_reason` | conditional | string | Required exactly for EXCLUDED rows |
| `source_row`, `source_file` | yes | row >=1; string | Source traceability |

No contract validator performs allele flipping or statistical transformation. Those operations belong to the authoritative harmoniser and must be recorded in `HarmonisationManifestV1`.

## Operation-specific acceptance gates

| Operation | Required fields/conditions |
|---|---|
| Harmonisation | row ID, chromosome, position, explicit resolved build, EA/OA, source trace; an effect representation as required by the study; validated reference bundle for reference checking |
| PLINK clumping | unique non-missing canonical `snp_id`, chromosome, position, p-value, explicit compatible build, ancestry, checksummed LD panel |
| VEP annotation | chromosome, position, verified genomic REF and ALT, explicit compatible build; EA/OA cannot substitute |
| Literature handoff | stable locus/variant/gene identifiers derived from validated post-GWAS artifacts, trait/study context, build for coordinate-based identifiers, provenance links |

Adapters must fail closed if their required subset is unavailable. Optionality in the interchange schema is not permission for a tool to run without its scientific requirements.

## Dataset manifest and artifact roles

`CanonicalSumstatsV1` records artifact URI/hash, format, row count, exact columns, one explicit genome build, effect-measure type, source artifacts, row-disposition counts, provenance, and an `artifact_role`. Included + excluded + review counts must equal the total. Mixed-build tables are prohibited; they must be split into separately identified artifacts.

The two roles are deliberately part of one versioned dataset contract rather than separate row schemas:

- `FULL_HARMONISATION` (H1) contains every governed row, including PASS, REVIEW, and EXCLUDED dispositions. It is the audit/reconstruction artifact and has no filtering parent.
- `ANALYSIS_READY` (H2) is the exact ordered PASS derivative of H1. It contains zero REVIEW and zero EXCLUDED rows and requires `AnalysisReadyLineageV1`.

`AnalysisReadyLineageV1` names the H1 `ArtifactRefV1`, filtering policy ID/version, input count, analysis-ready count, excluded count, and review count. The counts must reconcile, and the parent must also appear in H2's `source_artifacts`. The current policy is `gwas_agentic_ai.harmonisation.analysis_ready` version `1.0.0`: retain only rows whose governed disposition is PASS. The harmonisation boundary validates the authority's filtered output, then writes H2 with deterministic TSV order/newlines and gzip metadata. Repeating the operation on identical H1 bytes produces identical H2 bytes and SHA256.

## Phase 2B identifier and row mapping

The authoritative TSV now carries `source_row_id`, `original_identifier`, `snp_id`, `canonical_rsid`, `identifier_source`, and `rsid_backfilled`. `source_row_id` maps to canonical `row_id`; it is created from input ordinal before transformation and is the only scientific state-transfer key. `original_identifier` is immutable source evidence. When a missing identifier is backfilled from the pinned GRCh37 dbSNP asset, `snp_id` and `canonical_rsid` receive the rsID while the original remains missing and provenance records the backfill. A dbSNP conflict does not become a canonical rsID.

**Sample size.** `n_cases`, `n_controls`, `total_n` and `neff` are per-variant when the mapping config maps `n_cases` and `n_controls`, and study-level constants from the study config otherwise. `sample_size_source` records which: `per_variant`, or `study_level_fallback`. Rows whose mapped per-variant count is missing or not a positive integer are excluded with `missing_sample_size` / `invalid_sample_size`; the study-level value is never substituted. The run-level source is recorded in `HarmonisationManifestV1.run_flags.sample_size_source`. Requires harmoniser commit `0b92739` or later.

`reference_allele` and `alternate_allele` remain missing in Phase 2B. Reference classification of EA/OA is not represented as genomic REF/ALT without an explicit approved mapping rule.

## Phase 2C artifact profile

The Phase 2B written TSV uses `source_row_id/snp_id/canonical_rsid/chr/pos/pvalue`, while the original generic row-model vocabulary uses `row_id/variant_id/rsid/chromosome/position/p_value`. `PostGWASRequestV1` resolves this at one explicit adapter boundary; automatic aliases and silent identifier fallback are prohibited. H1 is never overwritten. Post-GWAS consumes only the separately identified H2 and records both hashes.

For PLINK, the exact `snp_id` is the tool key. `original_identifier` and `canonical_rsid` remain provenance and are never fallback keys. A unique non-rs `snp_id` is allowed because PLINK identifiers are not restricted to rsIDs; missing or duplicate values stop. For local VEP, explicit approved REF/ALT is mandatory irrespective of `snp_id` type.
