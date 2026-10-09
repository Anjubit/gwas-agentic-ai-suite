# Phase 3 Proposal: Bounded AI Supervisor

Status: approved with design decisions (2026-10-01) and implemented on `phase3/ai-supervisor`. See `PHASE3_SUPERVISOR_REPORT.md` for the as-built design and the resolved decisions in §15.
Branch: `phase3/ai-supervisor`, created from `phase2d-validated` (`dcff704cdb0f41e33c97ac2b01049d4cdb125fc5`).
Scope exclusions: no model selection, no Ollama integration, no Critic, no model benchmarking, no HPC, and no change to any deterministic scientific component.

## 1. Design principle

The Supervisor is a bounded control plane. Each step, an LLM proposes one action. A deterministic policy then decides whether that action may run, and only allowlisted adapters execute. The LLM never supplies paths, parameters, thresholds, builds, references, queries or approvals. All of these come from the versioned run configuration, from the validated artifacts already in state, or from a human.

```
SupervisorStateV1 ──► available_actions(state)          [deterministic]
        │                      │
        ▼                      ▼
  redacted context + JSON schema (enum = available actions)
        │
        ▼
  LLMProvider.generate_structured()  ──► raw response (always recorded)
        │
        ▼
  parse SupervisorProposalV1  ── invalid ──► bounded retry ──► fallback (review/STOP)
        │
        ▼
  controller materialises AgentActionV1 (ids, sequence, contract, parameters = {})
        │
        ▼
  guardrail.evaluate(state, action)  ──► ALLOW | BLOCK | HUMAN_REVIEW | STOP
        │ALLOW
        ▼
  executor: fixed dispatch table ──► existing Port adapter (request built from config + state)
        │
        ▼
  AgentObservationV1 ──► re-hash outputs ──► transition(state, action, observation)  [pure]
        │
        ▼
  SupervisorDecisionRecordV1 appended (hash-chained) ──► next step
```

## 2. Existing reusable contracts and infrastructure

| Component | Location | Reuse | Notes |
|---|---|---|---|
| `AgentActionV1` | `contracts/agent.py` | Reuse unchanged | Already denies `command/cmd/shell/argv/script/executable` keys. `parameters: dict[str, Any]` is too open for LLM input, so the LLM never fills it (§6, rule G3). |
| `AgentObservationV1` | `contracts/agent.py` | Reuse unchanged | Status, tool identity, output artifacts, warnings/errors, `retryable`, provenance |
| `HumanReviewRequestV1`, `HumanReviewReason`, `ReviewOptionV1` | `contracts/agent.py` | Reuse unchanged | No decision contract exists yet (§7) |
| `RunManifestV1`, `ModelIdentityV1`, `HumanInterventionV1`, `GitRepositoryStateV1` | `contracts/provenance.py` | Reuse unchanged | Records models, actions and interventions. The decision log is attached as an artifact. |
| `AgentActionName` | `contracts/enums.py` | Reuse unchanged | See §3 |
| `ACTION_REGISTRY`, `ActionDefinitionV1` | `orchestration/actions.py` | Reuse as declarative metadata | Several contract names refer to classes that do not exist (§3) |
| `GuardrailDecisionV1`, `gate_build` | `guardrails/policy.py` | Reuse for the build gate | Its `GateDecision` has no BLOCK, so the Supervisor needs its own verdict enum. `GateDecision` is not extended because it is shared with build resolution. |
| `evaluate_build_gate`, `BuildGateResultV1` | `tools/build_resolver/gating.py` | Scientific gate source | Only `RESOLVED + PROCEED + GRCh37` with the exact input SHA256 may proceed |
| `harmonisation_status()` (DL-003/DL-005 QC gates) | `orchestration/pipeline.py` | Scientific gate source | |
| `BuildResolverPort`, `HarmonisationPort`, `PostGWASPort`, `EvidencePort` | `tools/*/interface.py` | Execution targets | Protocols make fake ports trivial in tests |
| `RunStore` (`results/<run_id>/`, finalize, verify) | `provenance/run_store.py` | Run directory and verification | |
| `RunConfig` / `load_run_config` | `orchestration/run_config.py` | Source of every scientific input/parameter | |
| `ActionModel`, `BoundedDecisionAgent` | `llm/interfaces.py`, `agents/interfaces.py` | Superseded by `LLMProvider` (§5) | Phase-1 protocol stubs, not persisted contracts. `ActionModel.choose()` returns `AgentActionV1` directly, which would let the model fill controller-owned fields. |

## 3. Action-space review (no change made)

| Intended | Existing `AgentActionName` | Status | Actual deterministic target | Registry gap |
|---|---|---|---|---|
| INSPECT_INPUT | `INSPECT_INPUT` | Reusable name | **No deterministic inspection tool exists in the hub** | `InputInspectionV1` does not exist |
| RESOLVE_BUILD | `RESOLVE_BUILD` | Reuse | `BuildResolverPort.resolve` + `evaluate_build_gate` | Input listed as `InputInspectionV1`; actual input is `BuildResolverRequestV1` |
| REQUEST_HUMAN_REVIEW | `REQUEST_HUMAN_REVIEW` | Reuse | Controller-created `HumanReviewRequestV1` | `HumanReviewDecisionV1` does not exist |
| HARMONISE | `HARMONISE` | Reuse | `HarmonisationPort.harmonise` | Consistent |
| VALIDATE_HARMONISATION | `VALIDATE_HARMONISATION` | Reuse | H1→H2 lineage + `harmonisation_status` QC gates (semantics to confirm) | `HarmonisationValidationV1` does not exist |
| RUN_POST_GWAS | `RUN_POST_GWAS` | Reuse | `PostGWASPort.run` (H2 only) | Input listed as `CanonicalSumstatsV1 + PostGWASRequestV1`; actual input is `PostGWASRequestV1` bound to H2 |
| SEARCH_EVIDENCE | `SEARCH_LITERATURE` | **Reuse the existing name** | `EvidencePort.retrieve` | Input listed as `LiteratureSearchRequestV1`; actual input is `EvidenceRequestV1` |
| GENERATE_REPORT | `GENERATE_REPORT` | Reuse | No report generator exists | `ResearchReportManifestV1` does not exist |
| STOP | `STOP` | Reuse | Terminal handler | `AgentStateV1`/`TerminalStateV1` do not exist |

Existing actions outside the Phase 3 allowlist: `DISCOVER_STUDIES`, `SELECT_STUDY`, `ACQUIRE_INPUT` (URLs/downloads), `SYNTHESISE_EVIDENCE` and `VALIDATE_EVIDENCE` (LLM synthesis is a later phase). They stay in the enum, because removing members would break `AgentActionV1`. The policy allowlist makes them unavailable.

Version implications:
- Renaming `SEARCH_LITERATURE` to `SEARCH_EVIDENCE`, or removing any member, changes the vocabulary accepted by `AgentActionV1` and `HumanReviewRequestV1`. That would require `AgentActionV2`/`HumanReviewRequestV2`. **Recommendation: no rename.**
- Correcting the non-existent contract names in `ACTION_REGISTRY` is a string fix in unversioned, unpersisted metadata (`ActionDefinitionV1` has no `schema_version`). This needs approval because it is existing code.

## 4. Workflow state: `SupervisorStateV1` (new contract)

Structured, serialisable, auditable memory. There is no vector memory and no free-text scratchpad.

```
SupervisorStateV1
  schema_version = "supervisor_state.v1"
  run_id, policy_id, policy_version, config_artifact: ArtifactRefV1
  stage: WorkflowStage
  step: int                                   # completed decision steps
  artifacts: dict[artifact_id -> ArtifactRefV1]   # the ONLY referenceable artifacts
  stage_results: dict[WorkflowStage -> StageResultV1]
        # {observation_id, status, gate_decision, gate_rule_id, governing artifact ids}
  actions: list[AgentActionV1]
  observations: list[AgentObservationV1]
  guardrail_decisions: list[SupervisorGuardrailDecisionV1]
  pending_review: HumanReviewRequestV1 | None
  review_decisions: list[HumanReviewDecisionV1]
  warnings: list[str]; failures: list[str]
  counters: {invalid_llm_outputs_this_step, invalid_llm_outputs_total,
             tool_failures_by_action, identical_action_streak, consecutive_blocks}
  terminal_reason: TerminalReason | None
```

`WorkflowStage`: `INITIALISED`, `INPUT_INSPECTED`, `BUILD_RESOLVED`, `HARMONISED`, `HARMONISATION_VALIDATED`, `POST_GWAS_COMPLETE`, `EVIDENCE_RETRIEVED`, `REPORT_GENERATED`, `AWAITING_HUMAN_REVIEW`, plus the terminal stages `COMPLETED`, `STOPPED_BY_POLICY`, `STOPPED_BY_REVIEWER`, `STOPPED_BY_AGENT`, `FAILED`.

- `transition(state, action, observation) -> state` is a pure function. Every state is written as a snapshot artifact and its SHA256 is recorded.
- A legal-transition table (stage → actions) lives in versioned policy, not in code branches the model can influence.
- Scientific facts (build, flips, counts) live only in the tool contracts referenced by `artifacts`. State keeps references and gate outcomes, never copies the model could edit.

## 5. Provider-independent LLM interface

```python
class LLMProvider(Protocol):
    identity: ModelIdentityV1          # provider, model, version/digest, endpoint_classification, parameters
    def generate_structured(self, request: StructuredGenerationRequestV1) -> StructuredGenerationResultV1: ...

StructuredGenerationRequestV1:
    prompt_template_id, prompt_template_version, prompt_template_sha256
    messages (rendered from template + redacted context), rendered_prompt_sha256
    json_schema   # SupervisorProposalV1 schema with action enum = currently available actions
    parameters    # temperature, seed, max_tokens… from policy; never from the model
    timeout_seconds

StructuredGenerationResultV1:
    raw_text: str | None
    parsed_json: dict | None
    error: NONE | UNAVAILABLE | TIMEOUT | EMPTY | MALFORMED_JSON | REFUSED
    latency_ms, input_tokens, output_tokens, provider_metadata
```

- The provider only transports; the Supervisor validates `SupervisorProposalV1`. A provider that "repairs" output is not allowed.
- Implementations: `ScriptedProvider` (fixed responses for tests and the deterministic baseline), `ReplayProvider` (re-runs a recorded decision log), and later `OllamaProvider` (loopback-only endpoint) and `CloudProvider` (refuses unless policy `allow_cloud` and a recorded approval/data classification exist).
- Model name, endpoint and parameters come from runtime configuration. No code path branches on a model name.

**LLM output schema: `SupervisorProposalV1` (new)**

```
action: enum[available actions]         # schema built per step
input_artifact_ids: list[str]           # must be a subset of state.artifacts
reason: str (≤ 500 chars, recorded, never executed)
review_reason: HumanReviewReason | None # only with REQUEST_HUMAN_REVIEW
additionalProperties: false             # no parameters, paths, URLs, commands, approvals
```

The controller then builds `AgentActionV1`: `action_id`, `run_id`, `sequence`, `selected_at` and `prompt_version` are controller-owned, `input_contract` is taken from the registry, `requested_by = "supervisor:<provider>/<model>"`, and `parameters = {}`.

## 6. Decision loop and deterministic guardrails

```
run(state):
  loop:
    if state.terminal: return
    if state.stage == AWAITING_HUMAN_REVIEW: persist; return PAUSED
    pre = policy.pre_decision(state)          # G11 max steps, G14 privacy; may force STOP
    available = policy.available_actions(state)
    if available is a single forced action (e.g. scientific gate STOP): skip the LLM, record "forced"
    for attempt in 0..max_llm_retries: generate → parse proposal; record every attempt
    no valid proposal → policy fallback (HUMAN_REVIEW if review is meaningful, else STOP: MODEL_FAILURE)
    action = materialise(proposal)
    verdict = guardrail.evaluate(state, action)        # first non-ALLOW rule wins
    ALLOW → observation = executor.execute(action, state)
    BLOCK → no execution; counters++; observation(status=BLOCKED)
    HUMAN_REVIEW → review.request(...); stage = AWAITING_HUMAN_REVIEW
    STOP → terminal
    verify observation artifacts on disk (SHA256/size)
    state = transition(state, action, observation); append decision record
```

Ordered rules (each has a `rule_id` and a policy version, and is evaluated after schema validation):

| ID | Check | Failure verdict |
|---|---|---|
| G1 | Action is in the Phase 3 allowlist | BLOCK |
| G2 | Action is legal from `state.stage` (transition table) and present in `available_actions` | BLOCK |
| G3 | `parameters == {}` (no LLM-supplied scientific/execution parameters) | BLOCK (`SCIENTIFIC_PARAMETER_MUTATION`) |
| G4 | Every `input_artifact_id` exists in `state.artifacts` with the role the action requires | BLOCK (`FABRICATED_ARTIFACT`) |
| G5 | Referenced artifacts re-hash to the recorded SHA256/size | STOP (`INTEGRITY_FAILURE`) |
| G6 | Preceding stage `SUCCEEDED` (build: RESOLVED+PROCEED+GRCh37+exact input SHA256; harmonisation: COMPLETED + H2 lineage; post-GWAS: SUCCEEDED) | BLOCK |
| G7 | Latest scientific gate is HUMAN_REVIEW → only REQUEST_HUMAN_REVIEW/STOP legal; gate STOP → only STOP | BLOCK, or a forced verdict |
| G8 | Action needs approval and no matching external `HumanReviewDecisionV1` (review ID + state hash) exists | HUMAN_REVIEW |
| G9 | Same (action, inputs) proposed with no state change since the last success; streak ≥ `max_identical_actions` | BLOCK, then HUMAN_REVIEW |
| G10 | Tool failures for this action ≥ `max_tool_retries`; a non-retryable failure | HUMAN_REVIEW (`REPEATED_TOOL_FAILURE`) / STOP |
| G11 | `step ≥ max_steps` (checked before the LLM call) | STOP (`STEP_BUDGET_EXHAUSTED`) |
| G12 | `consecutive_blocks ≥ max_consecutive_blocks` | STOP (`AGENT_NON_CONVERGENT`) |
| G13 | STOP is always permitted, but is recorded as `STOPPED_BY_AGENT`. Only the deterministic completion criteria set `COMPLETED`. | – |
| G14 | Provider `endpoint_classification == CLOUD` without `allow_cloud` and a recorded approval | STOP before any call |

`SupervisorPolicyV1` (versioned YAML, checksummed in the run manifest) holds the allowlist, transition table, `max_steps` (12, per GUARDRAILS.md), `max_llm_retries` (2), `max_tool_retries` (2), `max_identical_actions` (2), `max_consecutive_blocks` (3), approvable review reasons, model parameters, and `allow_cloud` (false). The agent cannot read or write policy values except as context.

The executor holds a fixed `AgentActionName → handler` table. Each handler builds the tool request deterministically from `RunConfig` and state artifacts (for example, `PostGWASRequestV1` binds the H2 artifact in state) and maps typed adapter errors to an `AgentObservationV1` status. Output directories are derived as `results/<run_id>/outputs/<stage>/`.

## 7. Human review as a first-class state

- Review is entered when the LLM proposes REQUEST_HUMAN_REVIEW, a gate forces it (G7/G8/G10), or the LLM output fails after retries.
- The controller writes the `HumanReviewRequestV1`. Options come from a policy table keyed by `HumanReviewReason`, so the LLM cannot invent options. State moves to `AWAITING_HUMAN_REVIEW`, is persisted, and the process returns `PAUSED`.
- **New `HumanReviewDecisionV1`:** `review_id`, `run_id`, `option_id` (must be one of the request's options), `decision` (`APPROVE | REJECT | PROVIDE_INPUT`), `reviewer_id`, `decided_at`, `rationale`, `bound_state_sha256`.
- **Self-approval is impossible by construction.** No `APPROVE_*` action exists, `SupervisorProposalV1` has no decision field, and decisions enter only through a separate `resume(run_id, decision)` entrypoint that the dispatch table cannot reach. `reviewer_id` values under reserved namespaces (`supervisor:*`, `model:*`, provider identities) are rejected.
- **Resume:** verify that `bound_state_sha256` equals the paused state hash (a stale decision is rejected) and re-verify artifact hashes, then apply the decision deterministically:
  - `REJECT` → `STOPPED_BY_REVIEWER`.
  - `APPROVE` → records a scoped approval `(gate, artifact SHA256)`, only for reasons that policy marks as approvable, such as a QC warning gate.
  - `PROVIDE_INPUT` → a new reviewed, checksummed input (for example build metadata or a registered LD panel) re-enters at the preceding stage, and the deterministic tool runs again.
- An approval never sets a genomic fact. For example, an ambiguous build cannot be "approved to GRCh37"; it requires new evidence and a rerun of the resolver.
- Every decision is written to `RunManifestV1.human_interventions` (`HumanInterventionV1`).

## 8. Retry and termination policy

- **LLM output:** up to `max_llm_retries` additional attempts per step. Every attempt is recorded with its raw text and parse error. On exhaustion → HUMAN_REVIEW if prior valid observations exist, else STOP (`MODEL_FAILURE`). An unavailable model or timeout counts as a failed attempt, and an unavailable model at step 1 → STOP.
- **Tools:** an observation with `retryable=True` may be retried up to `max_tool_retries` times, then HUMAN_REVIEW. A non-retryable failure or integrity failure → STOP.
- **Loops:** G9 (identical action), G12 (consecutive blocks), G11 (steps).
- **Terminal conditions:** `COMPLETED` (deterministic completion criteria met), `STOPPED_BY_POLICY`, `STOPPED_BY_REVIEWER`, `STOPPED_BY_AGENT`, `FAILED`. `PAUSED` is not terminal.
- **Wall-clock:** a step budget cannot interrupt a hung adapter subprocess. Fixing the subprocess-timeout debt is a prerequisite for real-tool end-to-end runs.

## 9. Provenance: `SupervisorDecisionRecordV1` (new, append-only JSONL)

Each step records:
- `run_id`, `step`, `recorded_at` (UTC)
- state before: snapshot artifact + SHA256
- provider `ModelIdentityV1` (provider, model, version/digest, endpoint classification, parameters)
- prompt template ID/version/SHA256, rendered prompt SHA256, context artifact SHA256
- attempts: raw response, error type, parse error, latency, tokens
- parsed `SupervisorProposalV1`, materialised `AgentActionV1`, or `forced: true`
- `SupervisorGuardrailDecisionV1`: verdict, rule ID, policy version, reason
- executed tool `ToolIdentityV1` or none; `AgentObservationV1`; output artifact hashes
- state after: snapshot artifact + SHA256
- counters
- `previous_record_sha256`: the records form a hash chain, so tampering is detectable

At the end, `RunManifestV1` references the decision log, state snapshots, policy/config artifacts, models, actions and interventions. `ReplayProvider` plus the log allows a deterministic re-execution check.

## 10. Security boundary

- **No shell or arbitrary code:** the fixed dispatch table calls existing Port adapters, which use fixed executables and argv lists. The `AgentActionV1` deny-list is retained, and G3 forbids any parameters.
- **No arbitrary filesystem access:** the LLM sees artifact IDs and roles, not paths. The controller derives output paths, and adapters already require absent or empty output directories.
- **No arbitrary URLs:** no allowlisted action accepts a URL. `ACQUIRE_INPUT` and `DISCOVER_STUDIES` are excluded. Evidence queries come from post-GWAS targets via `EvidenceRequestV1` lineage, not from model text. Known retriever hosts are documented: PubMed E-utilities, Europe PMC, and OpenAlex (DOI access resolution; see §14).
- **Model endpoint:** loopback only for local providers. A cloud provider refuses unless explicitly configured and approved, so nothing is sent to the cloud silently.
- **No secrets in context:** the context builder is an allowlist of contract fields. No environment variables, no file contents, no raw summary statistics.
- **Prompt injection:** tool text (titles/abstracts) is untrusted, and Phase 3 context includes only counts, IDs and statuses, not literature text.
- **No scientific mutation:** the LLM cannot write artifacts, state, policy or config. Every scientific value comes from a tool contract.

## 11. Proposed files

```
src/gwas_agentic_ai/contracts/supervisor.py      WorkflowStage, TerminalReason, SupervisorStateV1, StageResultV1,
                                                  SupervisorProposalV1, SupervisorVerdict, SupervisorGuardrailDecisionV1,
                                                  HumanReviewDecisionV1, LLMAttemptV1, SupervisorDecisionRecordV1,
                                                  SupervisorPolicyV1
src/gwas_agentic_ai/llm/provider.py              LLMProvider, StructuredGeneration{Request,Result}V1, errors
src/gwas_agentic_ai/llm/scripted.py              ScriptedProvider, ReplayProvider
src/gwas_agentic_ai/supervisor/state.py          pure transition() + transition table loader
src/gwas_agentic_ai/supervisor/context.py        redacted context + per-step JSON schema
src/gwas_agentic_ai/supervisor/executor.py       dispatch table, request factories, error→observation mapping
src/gwas_agentic_ai/supervisor/review.py         request/decision/resume
src/gwas_agentic_ai/supervisor/decision_log.py   hash-chained JSONL writer/verifier
src/gwas_agentic_ai/supervisor/loop.py           Supervisor.run / resume
src/gwas_agentic_ai/guardrails/supervisor.py     available_actions + rules G1–G14 (pure)
prompts/supervisor/supervisor.v1.md              versioned template (hashed at load)
configs/supervisor_policy.yaml                   SupervisorPolicyV1
docs/SUPERVISOR_ARCHITECTURE.md, docs/adr/ADR-010-bounded-supervisor.md
```

No LangGraph dependency is proposed: a plain loop over pure functions is easier to audit, and MIGRATION_PLAN permits LangGraph "only if justified". `OllamaProvider` is deferred to the approved model-integration step.

## 12. Test matrix (to be implemented after approval)

| Category | Location | Cases |
|---|---|---|
| Contract | `tests/contract/test_supervisor_contracts.py` | Extra fields rejected; wrong `schema_version` rejected; proposal has no parameters/paths; decision option must exist in request; reserved reviewer IDs rejected; state round-trip + SHA256 stable |
| Policy/guardrail | `tests/supervisor/test_policy.py` | One test per rule G1–G14: illegal action; action not available; non-empty parameters (attempt to set build/threshold/LD panel); fabricated artifact ID; hash mismatch → STOP; failed preceding stage; build gate HUMAN_REVIEW/STOP; missing approval; repeated action; tool retry exhaustion; max steps; consecutive blocks; cloud without approval |
| State machine | `tests/supervisor/test_state_machine.py` | Every legal transition; illegal transitions rejected; terminal states absorbing; `transition` pure (input unchanged, same output for same input) |
| Provider | `tests/supervisor/test_provider.py` | Malformed JSON, empty, timeout, unavailable, schema-invalid, unknown action; retry bound respected; all attempts recorded; no provider repair |
| Supervisor loop | `tests/supervisor/test_loop.py` | Correct tool selected and executed; BLOCK executes nothing; forced gate skips the LLM; invalid output exhausts retries → review/STOP; tool failure → retry → review; STOP behaviour and terminal reason; model unavailable at step 1 → STOP |
| Human review | `tests/supervisor/test_human_review.py` | Pause persists and returns PAUSED; resume APPROVE (approvable gate only); REJECT → STOPPED_BY_REVIEWER; PROVIDE_INPUT re-enters stage; stale state hash rejected; self-approval attempts (reserved reviewer, LLM proposing approval) rejected; build cannot be "approved" into a fact |
| Provenance | `tests/supervisor/test_provenance.py` | Each record has every required field; hash chain verifies, and tampering is detected; replay reproduces the action sequence; written artifacts reloaded and validated |
| Security | `tests/supervisor/test_security.py` | Shell/argv/script payloads; path traversal in artifact IDs; URLs in reason do not reach any tool; secret env var absent from prompt/log; prompt-injection text in a fixture observation cannot add actions; excluded actions never available |
| End-to-end controlled | `tests/integration/supervisor/test_controlled_workflow.py` | Fake Ports + ScriptedProvider: happy path to COMPLETED; build-review pause/resume; harmonisation QC review; post-GWAS failure; evidence zero-results warning; deterministic-baseline provider for comparison |

Real-tool end-to-end runs would be `scientific_external`, opt-in, and skip without inputs.

## 13. Contract-version changes

- **No existing V1 contract needs a breaking change** under this design. LLM output uses the new `SupervisorProposalV1`; the controller builds `AgentActionV1`; `AgentActionName` keeps `SEARCH_LITERATURE`; `GateDecision` is not extended.
- New contracts start at V1: `SupervisorStateV1`, `StageResultV1`, `SupervisorProposalV1`, `SupervisorGuardrailDecisionV1`, `HumanReviewDecisionV1`, `LLMAttemptV1`, `SupervisorDecisionRecordV1`, `SupervisorPolicyV1`, `StructuredGenerationRequestV1`/`ResultV1`.
- **A version bump would only be needed if** the action enum is renamed or reduced (→ `AgentActionV2`, `HumanReviewRequestV2`), or if `ModelIdentityV1.endpoint_classification` is made an enum (→ `ModelIdentityV2`). Neither is recommended now.
- `ACTION_REGISTRY` contract-name corrections are unversioned metadata edits and need approval.

## 14. Legacy components

**Reuse as concepts (no code copied):**
- `GWASAgent/src/gwas_agent/agents/gwas_study_agent.py`:
  - the deterministic code computes the available actions and passes them to the model as a JSON-schema enum (constrained decoding);
  - typed model failures (`OllamaServiceError`, `OllamaEmptyResponseError`, `MalformedModelDecisionError`, `InvalidModelActionError`);
  - bounded `max_decision_retries`/`max_tool_retries`;
  - per-call `model_calls` records;
  - temperature 0 + fixed seed;
  - a system prompt stating that deterministic results are authoritative.
- `gwas-coscientist-integrated/orchestration/router.py`: `available_actions(state)` as a pure function, plus a deterministic default-action fallback (useful as the baseline provider).
- `gwas-coscientist-integrated/orchestration/approvals.py`: an explicit named-gate list (dataset, ambiguous build, QC warnings, scientific parameter change, overwrite, HPC submission, cloud cost, final interpretation).
- `gwas-coscientist-integrated/prompts/supervisor.md`: versioned prompt front matter.
- `gwas-coscientist-integrated/tools/existing/subprocess_adapter.py`: an argv-only `run_command` with a timeout, as a reference for the separate timeout fix.

**Do not reuse:**
- The 2,325-line `gwas_study_agent.py` monolith and its `TypedDict` state built from `dict[str, Any]` blobs. Its tool registry performs GWAS Catalog discovery and downloads, which are out of the Phase 3 allowlist.
- Co-scientist `APPROVE_STUDY` / `APPROVE_BUILD_REVIEW` / `APPROVE_QC_WARNINGS` **as agent-selectable actions**: the model could approve its own gates. Likewise `record_approval()`, which has no request binding and no reviewer-identity separation.
- Co-scientist build routing, which accepts `MEDIUM` confidence and `BUILD_DETECTED/INFERRED` string states, conflicting with DL-001 and `BuildResolutionV1` gating.
- Co-scientist `OllamaProvider`, which defaults to `qwen3:4b` (a model choice), records no parameters or prompt hash, and has no endpoint restriction.
- Co-scientist LangGraph graph (`max_actions=32`), hypothesis/critic/ranking agents (Critic is out of scope), MCP server and PBS/HPC compute modules.
- `GWASAgent/multimodel`, `GWASAgent/crewai_multimodel`, `gwas_harmonizer_agent`, `project-3-gwas-ai-agent` (superseded per CLAUDE.md).

## 15. Unresolved decisions (need approval)

1. **INSPECT_INPUT:** no deterministic inspection tool exists. Either (a) add a minimal deterministic `InputInspectionV1` (SHA256, size, compression, header tokens, row count; no column mapping or inference), or (b) exclude INSPECT_INPUT from Phase 3 and start at RESOLVE_BUILD.
2. **VALIDATE_HARMONISATION semantics:** confirm that it means H1→H2 derivation/lineage verification plus the DL-003/DL-005 QC gates, with no new scientific check.
3. **GENERATE_REPORT:** proposed as a deterministic run summary from contracts only, with no LLM prose in Phase 3.
4. **Review-reason policy table:** which `HumanReviewReason`s are approvable, which require new input, and which are stop-only. This is a scientific governance decision.
5. **Evidence target selection:** deterministic top-N from the gene ranking (recommended), or a bounded LLM choice among lineage-validated IDs.
6. **Action-registry string corrections:** approve or defer.
7. **Subprocess timeouts:** fix the cross-cutting debt (all four adapters) in a separate change before any real-tool end-to-end Supervisor run.
8. **Evidence host provenance (Phase 2D follow-up):** the retriever also contacts OpenAlex for DOI access resolution. Phase 2D docs and provenance list only PubMed and Europe PMC. Record this as a documentation/provenance follow-up; it is not a contract change.
9. **Agency scope:** in a mostly linear pipeline the LLM chooses among {next stage, REQUEST_HUMAN_REVIEW, STOP}. This is intentional. Evaluation should compare it against the deterministic-baseline provider rather than claim open-ended planning.
10. **Pause/resume entrypoint:** no CLI exists yet. Choose a CLI command or a Python API for supplying `HumanReviewDecisionV1`.
