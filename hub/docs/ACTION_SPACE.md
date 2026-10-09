# Bounded Agent Action Space

The executable declaration is `gwas_agentic_ai.orchestration.actions.ACTION_REGISTRY`. It defines input/output contracts, preconditions, success/failure states, review conditions, and provenance for every action:

`DISCOVER_STUDIES`, `SELECT_STUDY`, `ACQUIRE_INPUT`, `INSPECT_INPUT`, `RESOLVE_BUILD`, `REQUEST_HUMAN_REVIEW`, `HARMONISE`, `VALIDATE_HARMONISATION`, `RUN_POST_GWAS`, `SEARCH_LITERATURE`, `SYNTHESISE_EVIDENCE`, `VALIDATE_EVIDENCE`, `GENERATE_REPORT`, and `STOP`.

The controller supplies only actions whose deterministic preconditions are true. Model output is parsed as `AgentActionV1`; unknown actions and extra fields fail validation. Tool output is an `AgentObservationV1`. The next decision sees the structured observation, permitting choose -> act -> observe -> revise while retaining a finite, auditable action space.

No action accepts shell text. `RUN_POST_GWAS` selects a validated request and workflow adapter, not a command. `STOP` must pass through a recorded terminal-state handler; it must not bypass completion/failure reason recording.

## Phase 3 Supervisor allowlist

`configs/supervisor_policy.yaml` allows only `RESOLVE_BUILD`, `HARMONISE`, `VALIDATE_HARMONISATION`, `RUN_POST_GWAS`, `SEARCH_LITERATURE`, `GENERATE_REPORT`, `REQUEST_HUMAN_REVIEW` and `STOP`. The workflow starts at `RESOLVE_BUILD`: there is no deterministic `INSPECT_INPUT` tool, and input/schema validation belongs to the scientific boundaries. `DISCOVER_STUDIES`, `SELECT_STUDY`, `ACQUIRE_INPUT`, `INSPECT_INPUT`, `SYNTHESISE_EVIDENCE` and `VALIDATE_EVIDENCE` remain in the enum (removing them would break `AgentActionV1`). `SupervisorPolicyV1` refuses them.

| Action | Fixed dispatch target |
|---|---|
| RESOLVE_BUILD | `BuildResolverPort` + `evaluate_build_gate`; only RESOLVED + PROCEED + GRCh37 with the exact input SHA256 passes |
| HARMONISE | `HarmonisationPort` (H1, H2 and QC metrics registered) |
| VALIDATE_HARMONISATION | H1/H2 identity, roles, parent lineage, governed filtering policy, `validate_analysis_ready_lineage`, then the DL-005 and DL-003 gates (no new method) |
| RUN_POST_GWAS | `PostGWASPort` (H2 only) |
| SEARCH_LITERATURE | `EvidencePort` with the top-N genes in the post-GWAS tool's own `rank` order (`evidence_targets` policy v1.1.0) |
| GENERATE_REPORT | deterministic `SupervisorReportV1` |
| REQUEST_HUMAN_REVIEW | persisted pause (`PendingReviewV1`) |
| STOP | terminal state |

Registry corrections (Phase 3): for allowlisted actions, contract names that referred to non-existent classes now name the actual contracts:
- `RESOLVE_BUILD` input → `BuildResolverRequestV1`;
- `VALIDATE_HARMONISATION` output → `StageResultV1`;
- `RUN_POST_GWAS` input → `PostGWASRequestV1`;
- `SEARCH_LITERATURE` input → `EvidenceRequestV1`;
- `GENERATE_REPORT` → `SupervisorStateV1` → `SupervisorReportV1`;
- `STOP` → `SupervisorStateV1`.

Non-allowlisted future actions keep their placeholder names.
