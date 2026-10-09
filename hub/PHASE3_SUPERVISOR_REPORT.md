# Phase 3 Report: Bounded AI Supervisor

Date: 2026-10-01
Branch: `phase3/ai-supervisor` (from `phase2d-validated`, `dcff704cdb0f41e33c97ac2b01049d4cdb125fc5`)
Status: implemented; pre-commit review. No Phase 3 commit has been made.

## 1. Principle

| | Responsibility |
|---|---|
| **AI decision** | Proposes one workflow action from a deterministically supplied legal set. |
| **Deterministic scientific authority** | Build resolution, harmonisation, H1/H2 validation, post-GWAS, literature retrieval and reporting produce and validate every scientific result. |

The guardrail has authority over the provider. The provider never sees paths, file contents or scientific values. It cannot supply parameters, references, thresholds or approvals, and it cannot call `resume()`.

No model is selected or integrated. The Supervisor was validated with three providers that involve no model: scripted, replay and a deterministic baseline. All end-to-end runs used fixture ports. This is **orchestration validation, not biological validation**.

## 2. Approved decisions and how they were implemented

| Decision | Implementation |
|---|---|
| 1. Start at RESOLVE_BUILD | Pipeline starts at `INITIALISED → RESOLVE_BUILD`. `INSPECT_INPUT` is refused by `SupervisorPolicyV1`. |
| 2. VALIDATE_HARMONISATION | Checks H1/H2 roles and identities against the registered artifacts and SHA256 re-verification, the H2 parent equal to H1, the governed filtering policy ID/version, existing `validate_analysis_ready_lineage` (row-exact PASS derivative plus byte-regeneration SHA256), and the build-contract lineage. It then applies the existing DL-005 and DL-003 gates from `qc_metrics.json`. No new method. |
| 3. GENERATE_REPORT | Deterministic `SupervisorReportV1` (JSON + Markdown) built only from state and tool contracts. Model reasons are excluded. A FINAL report is also written at termination. |
| 4. Human review | Persisted pause. Options come from the policy table. `APPROVE_CONTINUE` is only available on procedural gates. The build, escalation and SNV-mismatch gates are non-waivable, enforced by the contract validator. Decisions enter only through `Supervisor.resume()`. |
| 5. Evidence targets | `EvidenceTargetPolicyV1` (`top-n-ranked-genes@1.0.0`, top 3): score descending, then symbol, from the lineage-validated gene ranking. Selection is recorded in the observation. |
| 6. Action registry | Allowlisted actions now name existing contracts. `SEARCH_LITERATURE` is not renamed. |
| 7. Subprocess timeouts | Not mixed into Phase 3. The separate infrastructure commit is still required before any real-tool run (§16). |
| 8. OpenAlex | Documented as a DOI/access-enrichment host in `docs/EVIDENCE_ADAPTER.md` and `docs/PROVENANCE.md`. It is not a retrieval authority. |
| 9. Agency scope | The provider chooses among {next scientific action, REQUEST_HUMAN_REVIEW, STOP}. No choices were added. A deterministic baseline provider is included for comparison. |
| 10. Resume API | `Supervisor.resume(decision)` and `Supervisor.open(...)`: Python API only, no CLI yet. |

## 3. Contracts added (no existing contract mutated)

`contracts/supervisor.py` (all V1):
- `SupervisorProposalV1`, `SupervisorPolicyV1` (with `PipelineStepV1`, `ReviewGatePolicyV1`, `EvidenceTargetPolicyV1`), `SupervisorStateV1`;
- `StageResultV1`, `PendingReviewV1`, `ApprovalGrantV1`, `SupervisorCountersV1`, `SupervisorGuardrailDecisionV1`, `HumanReviewDecisionV1`;
- `ProviderAttemptV1`, `ProviderCallRecordV1`, `SupervisorDecisionRecordV1`, `SupervisorReportV1`;
- enums: `WorkflowStage`, `TerminalReason`, `SupervisorVerdict`, `StageGateStatus`, `ReviewGate`, `ReviewDecisionKind`, `ReviewRequestedVia`, `DecisionKind`, `ProviderErrorKind`, `EndpointClassification`.

`llm/provider.py`: `StructuredGenerationRequestV1`, `StructuredGenerationResultV1`.
`supervisor/inputs.py`: `SupervisorRunInputsV1`, `HarmonisationInputsV1`, `PostGWASInputsV1`.

These existing contracts are reused unchanged: `AgentActionV1`, `AgentObservationV1`, `HumanReviewRequestV1`, `RunManifestV1`, `ModelIdentityV1`, `HumanInterventionV1`, `AgentActionName`, `EvidenceRequestV1`, `EvidenceBundleV2`.

## 4. Files

**Added:**
- `src/gwas_agentic_ai/contracts/supervisor.py`;
- `src/gwas_agentic_ai/guardrails/supervisor.py`;
- `src/gwas_agentic_ai/llm/provider.py` and `src/gwas_agentic_ai/llm/scripted.py`;
- `src/gwas_agentic_ai/supervisor/`: `__init__`, `artifacts`, `context`, `decision_log`, `errors`, `executor`, `hashing`, `inputs`, `loop`, `report`, `review`, `router`, `state`;
- `configs/supervisor_policy.yaml`;
- `prompts/supervisor/supervisor.v1.md`;
- `PHASE3_SUPERVISOR_REPORT.md`;
- `docs/PHASE3_SUPERVISOR_PROPOSAL.md` (now marked approved);
- tests: `tests/supervisor_helpers.py`, `tests/contract/test_supervisor_contracts.py`, `tests/supervisor/` (10 files), `tests/integration/supervisor/test_supervisor_controlled_workflow.py`, `tests/agent/test_action_registry_contracts.py`.

**Modified:**
- `src/gwas_agentic_ai/orchestration/actions.py` (contract-name corrections only);
- `README.md`;
- `docs/ARCHITECTURE.md`, `docs/CONTRACTS.md`, `docs/GUARDRAILS.md`, `docs/PROVENANCE.md`, `docs/ACTION_SPACE.md`, `docs/EVIDENCE_ADAPTER.md`, `docs/MIGRATION_PLAN.md`.

Untouched: all deterministic scientific components, the Phase 2A–2D adapters, every sibling repository, benchmark truth sets, and the legacy `llm/interfaces.py`/`agents/interfaces.py` Phase-1 protocol stubs (superseded by `LLMProvider`, not deleted).

## 5. SupervisorStateV1

A frozen Pydantic model is the only Supervisor memory. There is no vector memory and no free-text scratchpad. It holds:
- stage and step;
- the artifact registry (ID → `ArtifactRefV1`) and current roles;
- stage results and the open gate;
- actions, observations and guardrail decisions;
- the pending review, review requests and decisions, and approvals;
- warnings, failures, counters and the terminal reason.

State changes only through `supervisor/state.py` (`apply_step`, `apply_review_decision`), which are pure and return a new validated object. Tools and providers never receive the state object. Every state is persisted (`state.json` plus an immutable `states/state-NNNN.json` snapshot) and hashed canonically.

## 6. Available-actions router

`supervisor/router.py::available_actions(state, policy)` is pure:
- terminal or paused → `[]`;
- open STOP gate → `[STOP]`;
- open review gate → `[REQUEST_HUMAN_REVIEW, STOP]`;
- otherwise the next pipeline action (only if its required input roles exist) plus `REQUEST_HUMAN_REVIEW` and `STOP`;
- `REPORT_GENERATED` → `[STOP]`.

The result is filtered by the allowlist. The provider gets this set as its JSON-schema enum and the per-action required artifact IDs as `action_inputs`. When exactly one action is legal, it runs without a provider call and is recorded as `FORCED_SINGLE_ACTION`.

## 7. Provider abstraction

`LLMProvider` exposes `name`, `model`, `endpoint` and `generate_structured(StructuredGenerationRequestV1) -> StructuredGenerationResultV1`.

- **Request:** run, step and attempt; prompt template ID/version/SHA256; system prompt; user prompt (`SUPERVISOR_CONTEXT_JSON:` plus the allowlisted context); prompt SHA256; JSON schema; parameters; timeout.
- **Result:** the exact raw text, the parsed JSON object or a typed error (`UNAVAILABLE`, `TIMEOUT`, `EMPTY`, `MALFORMED_JSON`), latency, tokens and metadata. Providers never repair output.
- **Validation:** the Supervisor validates `SupervisorProposalV1` itself (`SCHEMA_INVALID`). Any provider exception becomes `UNAVAILABLE`.

Implementations:
- `ScriptedProvider`: fixed responses or errors.
- `ReplayProvider`: replays a decision log, and in strict mode checks each prompt SHA256 (`REPLAY_DIVERGENCE`).
- `DeterministicBaselineProvider`: next scientific action, else review, else stop, through the same schema, guardrails and provenance.

There is no default model, and the source contains no model or vendor names (security test).

## 8. Guardrails

`guardrails/supervisor.py` implements G1–G14 as specified in `docs/GUARDRAILS.md`:

| Rule | Check | Verdict |
|---|---|---|
| G1 | allowlist | BLOCK |
| G2 | legal transition | BLOCK |
| G3 | no parameters | BLOCK |
| G4 | registered, current, exact artifact IDs | BLOCK |
| G5 | SHA256/size re-verification | **STOP** |
| G6/G8 | prerequisite passed or externally approved | BLOCK / HUMAN_REVIEW |
| G7 | open gate | BLOCK |
| G10 | tool retries | HUMAN_REVIEW |
| G9 | repeated identical action | HUMAN_REVIEW |
| G11 | step budget, before the provider is called | STOP |
| G12 | consecutive blocks | STOP |
| G13 | an agent STOP is never success | — |
| G14 | cloud endpoint without approval, before the provider is called | STOP |

Provider retries are bounded by `max_llm_retries`. An all-unavailable provider leads to STOP (`MODEL_UNAVAILABLE`); any other provider failure pauses for review (`MODEL_OUTPUT_FAILURE`).

Policy limits are 12 steps, 2 provider retries, 2 tool retries, 3 identical actions and 3 consecutive blocks.

**G9 note:** in this linear pipeline, G2 already prevents repeating a completed action and G10 bounds failing retries, so G9 is defence in depth. It is tested directly.

## 9. Tool-dispatch mapping (`supervisor/executor.py`)

| Action | Target | Gate / outcome |
|---|---|---|
| RESOLVE_BUILD | `BuildResolverPort` → `evaluate_build_gate` | PASSED only if RESOLVED+PROCEED+GRCh37 and the resolution names the exact input SHA256. Review → `BUILD_GATE`. STOP and non-GRCh37 → STOP gate. Input mutation → integrity STOP. |
| HARMONISE | `HarmonisationPort` | Registers the manifest, H1, H2 and QC metrics. Escalation → non-waivable review. |
| VALIDATE_HARMONISATION | deterministic H1/H2 validation | Lineage failure → STOP gate. DL-005 → non-waivable review. DL-003 → approvable review. |
| RUN_POST_GWAS | `PostGWASPort` with H2 | Result and outputs verified and registered. |
| SEARCH_LITERATURE | `EvidencePort` | Deterministic top-N targets; `EvidenceBundleV2` and integration manifest registered. |
| GENERATE_REPORT | deterministic report | `SupervisorReportV1` + Markdown. |
| REQUEST_HUMAN_REVIEW | persisted pause | `PendingReviewV1` and `review_request.json`. |
| STOP | terminal | `WORKFLOW_COMPLETE` only from `REPORT_GENERATED`; `SCIENTIFIC_GATE_STOP` at a STOP gate; otherwise `AGENT_STOP`. |

Error mapping:
- typed execution errors → FAILED, retryable;
- other typed adapter errors → FAILED, terminal `TOOL_FAILURE`;
- gate errors → STOP gate;
- integrity errors → `INTEGRITY_FAILURE`.

Untyped exceptions propagate (fail closed, §16).

## 10. Human review

Review requests are built by the controller (`requested_by = supervisor:controller`). Options come from the policy:

| Gate | Options |
|---|---|
| BUILD_GATE | PROVIDE_NEW_INPUT (`build_metadata`, rerun the resolver), STOP |
| HARMONISATION_ESCALATION, HARMONISATION_REFERENCE_MISMATCH_GATE | STOP |
| HARMONISATION_DROP_GATE | APPROVE_CONTINUE (→ HARMONISATION_VALIDATED), STOP |
| REPEATED_TOOL_FAILURE, MODEL_OUTPUT_FAILURE, REPEATED_ACTION, AGENT_REQUESTED | APPROVE_CONTINUE, STOP |

`resume()` verifies the following, otherwise raising `ReviewDecisionError`:
- the run is paused;
- run ID and review ID match;
- the paused-state SHA256 equals the current state hash and the decision-log head;
- the option is allowed;
- the reviewer is not an acting or reserved identity;
- the decision ID is unused;
- for PROVIDE_NEW_INPUT, exactly one input with the policy role, a new ID and verified bytes.

Approvals are `ApprovalGrantV1` objects scoped to the gate and its exact artifacts. `Supervisor.open()` reloads a paused run after verifying inputs, policy, state and the decision-log chain. There are no `APPROVE_*` actions, and the provider schema has no decision field.

## 11. Provenance and hash chain

One canonical-JSON `SupervisorDecisionRecordV1` is appended per step or resume. Each record carries `previous_record_sha256`. It records everything listed in `docs/PROVENANCE.md`, including exact raw provider responses for every attempt and the prompt and context hashes.

`verify_decision_log()` rejects edits, deletions, reordering and non-canonical lines. The last line is anchored by `SHA256SUMS` after finalisation, and by the state-hash equality check on reopen.

At termination the Supervisor writes:
- `final_report.json/.md`;
- `run_manifest.json` (`RunManifestV1`), which references the decision log, policy, final state, report and all artifacts, plus models only when a model provider was called;
- through `RunStore.finalize`: `manifest.json`, `SHA256SUMS` and the index entry.

Paused runs are not finalised.

## 12. Security restrictions

Tested rejections:
- shell commands (`command`, `argv`, unknown action names);
- Python (`python` field, `RUN_PYTHON`);
- filesystem paths and URLs as artifact references (`/etc/passwd`, `../`, `~/.ssh`, `https://`, `file://`);
- fabricated artifacts (G4);
- altered artifact bytes (G5 STOP before any tool call);
- model-supplied scientific parameters (`genome_build`, `parameters`, `ld_panel`, `beta`; operator settings unchanged);
- model-supplied approval (`decision` field, `APPROVE_*` actions);
- silent cloud use (CLOUD endpoint → STOP with zero provider calls).

Also tested:
- a URL inside the free-text reason never reaches any tool request or evidence query;
- secrets in the environment and filesystem paths are absent from provider requests and the decision log;
- the source contains no default model or vendor client.

## 13. Test results

Phase 3 tests (187 new):

| # | Category | File | Result |
|---|---|---|---|
| 1 | Contracts | `tests/contract/test_supervisor_contracts.py` | 43 passed |
| 2 | State machine | `tests/supervisor/test_supervisor_state_machine.py` | 10 passed |
| 3 | Available-actions router | `tests/supervisor/test_supervisor_router.py` | 26 passed |
| 4 | Guardrails | `tests/supervisor/test_supervisor_guardrails.py` | 20 passed |
| 5 | Provider abstraction | `tests/supervisor/test_supervisor_provider.py` | 12 passed |
| 6 | Scripted provider | `tests/supervisor/test_supervisor_scripted_provider.py` | 6 passed |
| 7 | Replay provider | `tests/supervisor/test_supervisor_replay_provider.py` | 2 passed |
| 8 | Human review | `tests/supervisor/test_supervisor_human_review.py` | 13 passed |
| 9 | Provenance / hash chain | `tests/supervisor/test_supervisor_provenance.py` | 9 passed |
| 10 | Security | `tests/supervisor/test_supervisor_security.py` | 25 passed |
| 11 | Deterministic baseline | `tests/supervisor/test_supervisor_baseline.py` | 4 passed |
| 12 | Controlled end-to-end | `tests/integration/supervisor/test_supervisor_controlled_workflow.py` | 15 passed |
| – | Registry contract names | `tests/agent/test_action_registry_contracts.py` | 2 passed |

Every required scenario is covered:
- normal workflow;
- illegal action;
- malformed and schema-invalid responses;
- unavailable prerequisite;
- hash mismatch;
- scientific gate failure (GRCh38, UNSUPPORTED);
- review pause, valid resume and invalid/self approval;
- repeated action (G9 unit; G12 end-to-end);
- provider retry exhaustion and provider unavailable;
- retryable, exhausted and non-retryable tool failure;
- fabricated artifact;
- scientific-parameter mutation;
- agent STOP;
- deterministic single-legal-action transition.

Complete repository:
- **Without external tool environments:** 342 passed, 28 skipped (earlier: 155 passed, 28 skipped).
- **With the real build-agent, harmoniser and reference environments:** 361 passed, 9 skipped (earlier: 174 passed, 9 skipped).
- The skips are unchanged: missing external inputs (Howard input, reviewed coordinate cases, LD panel, VEP, live-retrieval opt-in). They are not passes.
- By directory, without external environments: contract 95, regression 23, integration 89 passed / 21 skipped, scientific 3 passed / 7 skipped, agent 5, supervisor 127.
- `git diff --check`: clean.

## 14. Workflow results (fixtures; orchestration validation only)

**Scripted end-to-end.** The run passes through RESOLVE_BUILD → HARMONISE → VALIDATE_HARMONISATION → RUN_POST_GWAS → SEARCH_LITERATURE → GENERATE_REPORT → STOP, ending `COMPLETED / WORKFLOW_COMPLETE`.
- 7 steps and 7 records: 6 provider decisions and 1 forced STOP.
- Every guardrail verdict was ALLOW and every observation SUCCEEDED.
- All artifacts re-verified, `EvidenceBundleV2` reloaded, and `RunStore.verify` reported no changes.

**Human-review workflow.**
1. RESOLVE_BUILD returns AMBIGUOUS, which opens the review gate.
2. The provider chooses REQUEST_HUMAN_REVIEW, and the run pauses with reason `AMBIGUOUS_BUILD` and options `[PROVIDE_NEW_INPUT, STOP]`.
3. An APPROVE_CONTINUE decision is rejected.
4. A reviewer supplies reviewed `build_metadata`, recorded as a `HUMAN_REVIEW_RESUME` record.
5. The resolver reruns with the metadata path and resolves.
6. The pipeline completes: `COMPLETED`, 9 steps, 10 records.

The run manifest and the final report both record the intervention. A DL-003 drop-gate review was approved and completed in the same way. For the DL-005 mismatch gate and harmoniser escalation, only STOP was offered.

**Deterministic baseline.** It takes the same 7-step path as the scripted provider and produces identical gate results with 0 invalid outputs. At an ambiguous build it requests review, and at an UNSUPPORTED build it is forced to STOP (`SCIENTIFIC_GATE_STOP`). This gives the thesis a like-for-like non-AI comparator on the same tasks.

## 15. Phase 2D live retrieval record (2026-10-01, after the `phase2d-validated` tag)

This was one controlled run through the unmodified `AuthoritativeEvidenceAdapter`, using a fixture post-GWAS ranking that contains `FTO` so the lineage check still ran. It validates **live external retrieval only**.

- **Query:** `FTO obesity genome-wide association study`, target `gene-FTO` (GENE `FTO`), 5 results per source, searched at `2026-10-01T00:54:54Z`.
- **PubMed:** 5 results (PMIDs 37709864, 33006084, 35409166, 31852448, 38797326).
- **Europe PMC:** 5 results (`doi:10.64898/2026.09.02.26362007`, PMIDs 42297719, 42736351, 42553782, 42654346).
- **Deduplication:** 0 cross-source duplicates, so 10 unique records.
- **Classifications:** 9 ABSTRACT and 1 PREPRINT. Two records labelled `FULL_TEXT_OA` stay ABSTRACT because the full text was not fetched.
- **Bundle:** `live-fto-bundle:artifact`, `evidence_bundle.v2`, SHA256 `2dc9580072c2242afa6c8dc772453d1995b4b92915a5f4b732850ac2e26f0d8f`.
- **Integration manifest:** SHA256 `f506a3e3ca9f99cb9479dfa6c8898619aac1f0421175a553a884260db54fd7c5`.
- **Reload:** equal to the written bundle. No warnings or errors, no LLM used, 12.3 s.
- Generated files were not committed.

The run showed that the retriever also calls OpenAlex for DOI access enrichment. This is now documented.

## 15a. Deterministic HTML report (added after the report audit)

`supervisor/final_report.html` is a standalone HTML presentation (inline CSS, no JavaScript, no external resources) of the same `SupervisorReportV1` as `final_report.json`. The Markdown report was extended with the same facts. Tests confirm that re-rendering the JSON reproduces both files byte for byte.

Facts added after the audit:
- declared tool execution modes, with a prominent fixture warning;
- build status, build, confidence and resolver identity;
- H1/H2/excluded/review counts, the filtering policy and DL-003/DL-005 results;
- post-GWAS operations and the ranked-gene count;
- selected literature targets with rank, score and policy, and per-source counts;
- per-step decisions (proposer, action, guardrail verdict, rule, result);
- human-review details;
- the decision-log path, SHA256 and chain status, and artifact re-verification.

Also changed:
- The decision log is renamed `supervisor/decisions.jsonl`.
- `SupervisorTools` now requires `execution_modes` (`ToolExecutionModesV1`, no default), recorded in `SupervisorStateV1.execution_modes`.

Persistent fixture demonstration: `results/supervisor_demo/sup-demo-fixture-001/` (store root `results/supervisor_demo/`, so the committed `results/index.jsonl` stays untouched). Execution mode FIXTURE; COMPLETED in 7 steps.

## 15b. Subprocess timeouts and synthetic end-to-end validation

- **Bounded subprocesses (separable infrastructure change):** `tools/timeouts.py` defines named limits (git 30 s,
  evidence 15 min, post-GWAS 2 h, harmoniser 4 h). Every adapter subprocess and every git provenance call is
  bounded. A timeout raises the adapter's typed execution error; for git provenance the value is recorded as unknown.
  Tests: `tests/integration/test_subprocess_timeouts.py`. The changed files are the four adapters, `provenance/pins.py`
  and `tools/timeouts.py`, so the change can be committed separately ahead of the Supervisor work.
- **Synthetic validation:** see `docs/SYNTHETIC_VALIDATION.md`. Run 003 completed with all four real tools and the
  deterministic baseline provider.
  - Findings: a harmoniser defect (run 001); an EAF float32 representation effect; a Phase 3 evidence-target policy
    defect, fixed (v1.1.0, select by the post-GWAS tool's `rank`).

## 16. Unresolved issues and limitations

1. **Subprocess timeouts:** implemented (§15b) but not yet committed. They should be committed separately, before the Supervisor work.
2. **No real-tool run yet.** The Supervisor has been exercised only with fixture ports and the real evidence adapter over a fake retriever. A real-tool controlled run, starting with the deterministic baseline, should follow the timeout commit. Real post-GWAS remains blocked by the existing LD-panel and VEP gaps.
3. **Untyped exceptions:** an exception from a tool that isn't one of the typed errors propagates. The state stays persisted at the last completed step and the run is not finalised. There is no automatic recovery.
4. **No wall-clock budget** at Supervisor level. The provider timeout is passed in the request, but enforcing it is the provider's job.
5. **G5 cost:** every referenced artifact is re-hashed each step. That is correct but costs I/O on multi-GB H1 files.
6. **Agent-requested review loops:** if a reviewer keeps approving repeated agent-requested reviews, the loop is bounded only by the human and `max_steps`.
7. **Missing re-run paths:** the escalation and SNV-mismatch gates offer STOP only, because no reviewed configuration-replacement path exists for re-running harmonisation.
8. **Inherited environment:** the retriever subprocess inherits the environment, so optional `NCBI_EMAIL`, `OPENALEX_API_KEY` and `CROSSREF_EMAIL` reach those hosts. This is documented. Such variables are not written to prompts or logs.
9. **No resume CLI:** resume is a Python API only.
10. **Superseded stubs:** the legacy `ActionModel`/`BoundedDecisionAgent` Phase-1 stubs are superseded but still present.
11. **Policy thresholds:** the limits (12/2/2/3/3) and top-N = 3 are operational choices that have not been evaluated.

## 17. Exact work before Ollama integration

1. A separate, reviewed commit adding bounded subprocess timeouts and typed timeout errors to all four adapters and the git provenance helpers, with tests.
2. A versioned `ProviderConfigV1`: provider kind, model identifier, model digest, loopback endpoint, parameters and timeout. It is supplied at runtime, recorded in `RunManifestV1.models`, and has no default model.
3. `OllamaProvider` implementing `LLMProvider`:
   - loopback-only endpoint validation;
   - JSON-schema `format` from the request;
   - temperature and seed from the policy;
   - the model digest recorded via the local API;
   - errors mapped to `UNAVAILABLE`/`TIMEOUT`/`EMPTY`/`MALFORMED_JSON`;
   - no `think`/reasoning text stored as a decision;
   - recorded tests that use no model, plus an opt-in live test that skips without a configured model.
4. A review of prompt `supervisor.v1.md` wording. Any change bumps the prompt version and policy.
5. A real-tool controlled run with `DeterministicBaselineProvider` (Howard 2019 extract up to the existing gates), then the same task with a model provider.
6. A separately approved model-selection and benchmarking protocol: deterministic baseline vs LLM on identical tasks, measuring guardrail blocks, invalid outputs, review requests and terminal reasons. No composite "AI accuracy" score.
7. Optionally, a thin resume CLI over `Supervisor.open()` and `resume()`.

## 18. Legacy reuse

**Reused as concepts only (no code copied):**
- from GWASAgent: the deterministic available-action enum in the JSON schema, typed model-failure errors and bounded retries;
- from the integrated co-scientist: a pure router with a deterministic fallback (now the baseline provider), named approval gates and versioned prompt front matter.

**Not reused:**
- co-scientist `APPROVE_*` agent actions and the unbound `record_approval()`;
- MEDIUM-confidence build routing;
- the `qwen3:4b` provider default;
- LangGraph graphs;
- GWASAgent's 2,325-line study-agent monolith and download tools;
- Critic, hypothesis agents and HPC modules.
