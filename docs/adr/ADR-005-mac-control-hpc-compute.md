# ADR-005: Mac control / HPC compute separation

- Status: Accepted for Phase 1
- Decision: Mac hosts control, literature/models, registry, reports, and harness; PBS/Nextflow runs deterministic large-file workflows.
- Rationale: Separating decisions from compute reduces unsafe execution and supports controlled benchmarking.
- Consequence: `JobSpecV1` has workflow IDs and typed parameters but no command or script field.
