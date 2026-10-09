# ADR-004: Canonical summary-statistics schema

- Status: Accepted for Phase 1
- Decision: Use artifact-backed `CanonicalSumstatsV1` plus row schema; require explicit build and immutable row IDs; distinguish EA/OA from genomic REF/ALT.
- Rationale: Existing harmoniser and post-GWAS schemas are incompatible and correction propagation is unproven.
- Consequence: Optional interchange fields become operation-specific hard gates at adapters.
