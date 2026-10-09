# ADR-003: GenomeBuildResolver as build authority

- Status: Accepted with validation required
- Decision: Adapt `<REPO_ROOT>/build-resolver`; duplicate build detectors do not independently authorize processing.
- Rationale: It has the strongest standalone resolver and test surface.
- Consequence: Thresholds, first-N sampling, and coordinate coercion require Phase-2 validation; UNKNOWN/AMBIGUOUS/CONFLICT never proceeds silently.
