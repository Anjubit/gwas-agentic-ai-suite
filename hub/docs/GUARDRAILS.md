# Guardrails

## Scientific guardrails

- UNKNOWN build -> STOP or blocking human review; never scientific processing.
- AMBIGUOUS or conflicting build evidence -> blocking human review.
- GRCh36 -> represented explicitly but stopped until an approved conversion path exists.
- Reference mismatch, invalid canonical schema, unverified correction propagation, or mixed builds -> STOP.
- PLINK clumping without ancestry and a compatible checksummed LD panel -> STOP.
- VEP without explicit verified REF/ALT and compatible build -> STOP.
- Thresholds and reference selection are configuration-controlled and versioned; an LLM cannot change them.
- Build confidence authorization is an explicit named `BuildGatePolicyV1`; the adapter has no hidden minimum and does not change resolver thresholds.
- Distance grouping must be labelled `distance_based_loci`, never independent LD loci.
- Gene ranking must be described as deterministic prioritisation, not causal probability.

## Agent guardrails

- The agent selects one action from the finite `AgentActionName` allowlist.
- Available actions are computed by deterministic policy, not self-declared by the model.
- Every action has a declared input/output contract, preconditions, terminal states, review conditions, and provenance requirements.
- Maximum steps and retries are finite values in `configs/supervisor_policy.yaml` (12 steps, 2 provider retries, 2 tool retries, 3 identical actions, 3 consecutive blocks), subject to evaluation.
- Repeated failure -> blocking human review or STOP.
- Model output never overwrites a scientific artifact; corrections require deterministic tools and new checksummed artifacts.

### Phase 3 Supervisor guardrails (implemented)

`gwas_agentic_ai.guardrails.supervisor` evaluates every controller-built `AgentActionV1` in order. The first non-ALLOW verdict wins, and no provider output can change a verdict.

| Rule | Check | Verdict |
|---|---|---|
| G1 | action in the Phase 3 allowlist | BLOCK |
| G2 | legal from the current state (deterministic router) | BLOCK |
| G3 | no parameters on the action | BLOCK |
| G4 | artifact IDs registered and exactly the current required set | BLOCK |
| G5 | referenced artifacts re-hash to recorded SHA256/size | STOP (integrity) |
| G6/G8 | prerequisite stage passed; an unapproved review gate requires review | BLOCK / HUMAN_REVIEW |
| G7 | an open scientific gate restricts actions to review/STOP | BLOCK |
| G10 | tool failures beyond `max_tool_retries` | HUMAN_REVIEW |
| G9 | identical consecutive actions beyond `max_identical_actions` | HUMAN_REVIEW |
| G11 | step budget (checked before any provider call) | STOP |
| G12 | consecutive blocks reach `max_consecutive_blocks` | STOP |
| G13 | STOP before the pipeline completes is `STOPPED_BY_AGENT`, never success | — |
| G14 | cloud endpoint without `allow_cloud` and a recorded approval | STOP before any call |

Other rules:
- The provider's output schema (`SupervisorProposalV1`) has no parameter, path, URL, command or approval field. Artifact references must match the registered-ID pattern.
- Invalid structured output is retried within `max_llm_retries`. After that, an all-unavailable provider stops the run (`MODEL_UNAVAILABLE`); otherwise the run pauses for review (`MODEL_OUTPUT_FAILURE`).
- When the router leaves exactly one legal action, it executes deterministically without a provider call, and the record shows `FORCED_SINGLE_ACTION`.
- **QC gate verdict consistency:** VALIDATE_HARMONISATION does not trust a stored DL-003/DL-005 `requires_review` on its own. `qc_gate_consistency()` (`tools/harmonisation/validation.py`) re-applies the harmoniser's rule, `fraction > limit` strictly, to the gate's own numbers, and checks `rows / total_rows` when both counts are stored.
  - INCONSISTENT pauses for review on that gate's review key with rule `QC_GATE_INCONSISTENT`.
  - UNCHECKABLE (fraction or limit missing) pauses the same way with rule `QC_GATE_UNCHECKABLE`.
  - Both take precedence over the stored verdict. The report uses the same function and shows such a gate as INCONSISTENT, with a warning.
  - The governed build → harmonise pipeline (`orchestration/pipeline.py`, `scripts/run_pipeline.py`) applies the same function. Such a run finalises as `HUMAN_REVIEW_REQUIRED`, with reason `<gate>:QC_GATE_INCONSISTENT` or `<gate>:QC_GATE_UNCHECKABLE` and the checks in `qc_report.json` `gate_consistency`.
- **G14 endpoint classification (`OllamaProvider`)** does not rely on the URL. A model served through a loopback Ollama daemon can still run remotely. LOCAL requires positive evidence of local weights (`/api/show` `details.format == gguf` with tensors) and no remote signal. The remote signals are a `-cloud`/`:cloud` tag suffix, `remote_model`/`remote_host` in `/api/tags` or `/api/show`, or a non-loopback base URL. Anything else is CLOUD (fail closed) and stops at G14 before the first `/api/chat` call unless cloud use is approved. The classification and every signal behind it are recorded in `supervisor/provider/provider_classification.json`.
- **Model identity:** the configured digest is pinned and must match `/api/tags` before the run and again at finalisation. A post-run digest or classification change finalises the run as `<stage>:PROVIDER_INTEGRITY_FAILURE` and raises `SupervisorIntegrityError`.
- **Fail-closed generation:** possible prompt truncation (`prompt_eval_count + num_predict >= num_ctx`) is `UNAVAILABLE`. Output cut at `num_predict` (`done_reason=length`) is `MALFORMED_JSON` and is never repaired. A conflict between the policy's provider parameters and the provider config is `UNAVAILABLE`, with no call made. Thinking mode is fixed off (`think: false`), and any thinking text the server returns is measured and hashed.

## Execution guardrails

- Arbitrary shell commands and model-generated command lines are prohibited.
- `JobSpecV1` identifies an allowlisted versioned workflow and typed parameters; it exposes no command, argv, script, or shell field.
- A deterministic adapter validates parameters, references, resources, output paths, and backend before submission.
- Output is accepted only through `ResultManifestV1`, checksum verification, contract validation, and expected-output matching.

## Literature/evidence guardrails

- Evidence targets must trace to a named, checksummed `PostGWASResultV1` output; an LLM cannot invent target identity.
- Retrieval source, original/executed/expanded query, expansion mechanism, timestamp, result IDs, limit, filters, cache state, access scope, and stable identifier are recorded.
- The Phase 2D adapter permits only the reviewed PubMed plus Europe PMC structured-search path and invokes no LLM.
- OA/full-text availability is not retrieved full text. Abstract-only and title-only evidence remain explicitly classified.
- Duplicate publications are merged by stable identity and preserve all source/query provenance.
- A claim cannot cite an ID outside its retrieved bundle. Claimed evidence spans must be literal retrieved text.
- Citation-identifier validation, source availability, evidence-span binding, and semantic claim support are separate fields.
- Unsupported claims are marked `UNSUPPORTED`; absent evidence is `INSUFFICIENT_EVIDENCE`, not a negative biological result.
- Semantic support cannot be labelled validated without an identified validation mechanism/evaluator.
- Reports include claim-to-evidence links, limitations, provider/endpoint, prompt version, and whether only metadata/abstracts or actual full text was retrieved.
- External model/provider use requires recorded consent and data classification where policy demands it.

## HPC guardrails

- HPC runs deterministic compute only; LLM inference is not embedded in compute workflows.
- PBS/Nextflow templates are maintained by developers and selected by ID/version.
- Inputs are read-only where possible; run directories are isolated; reference identities and environment/container identities are fixed before submission.
- Scheduler cancellation, timeout, failure, and collection states are explicit and auditable.

## Human-review gates

Build uncertainty/conflict, unsupported builds, reference mismatch, missing ancestry/reference panel, invalid schemas, correction-propagation uncertainty, repeated tool failure, provider-policy exceptions, and unsupported literature claims create `HumanReviewRequestV1`. A review records named options, reviewer identity, decision, timestamp, rationale, and affected artifact/action. Approval cannot retroactively mutate source artifacts.

Phase 3 makes human review a persisted Supervisor state (`AWAITING_HUMAN_REVIEW`). Review options come from the versioned policy table, never from the model.

| Gate | Options |
|---|---|
| Build ambiguity/conflict/insufficient confidence (`BUILD_GATE`) | `PROVIDE_NEW_INPUT` (reviewed `build_metadata`, rerun the resolver) or `STOP` |
| Harmoniser escalation, DL-005 SNV reference-mismatch gate | `STOP` only |
| DL-003 drop gate, repeated tool failure, provider-output failure, repeated action, agent-requested review | `APPROVE_CONTINUE` or `STOP` |

- `SupervisorPolicyV1` refuses `APPROVE_CONTINUE` for the non-waivable scientific gates, so a reviewer can never "assume GRCh37".
- Decisions (`HumanReviewDecisionV1`) enter only through `Supervisor.resume()`. They must name the pending review and an allowed option, carry the paused-state SHA256, and come from a reviewer outside the `supervisor:`, `model:`, `provider:`, `llm:`, `agent:` and `system` namespaces.
- An approval is an `ApprovalGrantV1` scoped to that gate and the exact gate artifacts.

In Phase 2A, UNKNOWN, AMBIGUOUS, CONFLICT, and a resolved build below the explicitly configured confidence policy create blocking review. Since DL-001, a label-only or unvalidated build is `LOW` and always creates blocking review; `LOW` can never be a proceed confidence. Resolver ERROR and `OTHER`/unsupported builds STOP. No gate invokes harmonisation.

## Phase 2B harmonisation gates

- Only a `RESOLVED`, `PROCEED`, GRCh37 `BuildResolutionV1` for the exact input SHA256 may reach the current harmoniser adapter.
- GRCh38, GRCh36, unknown, ambiguous, conflict, unsupported, error, and human-review decisions fail before execution.
- GWASLab state is mapped only by unique immutable `source_row_id`; missing, duplicate, or unexpected identities stop processing.
- `check_ref()` classification must precede exactly one `flip_allele_stats()` correction. The adapter never repeats transformations.
- Required reference assets must be present in a checksummed registry and match the reference bundle paths.
- Palindromic, duplicate, and multiallelic-style records are excluded from the analysis-ready filtered artifact and routed to review.
- EA/OA never populate REF/ALT by ordering convention.
- Derived GRCh38 liftover output is not accepted as GRCh38 allele validation.

## Phase 2C post-GWAS gates

- The exact serialized build and harmonisation contracts, original-input hash, full H1 hash, and analysis-ready H2 hash must verify before execution.
- H1 may contain explicitly accountable PASS/REVIEW/EXCLUDED rows. H2 must contain only PASS rows and must name H1 plus an approved filtering policy/version.
- Wrong/missing H1 parent identity, non-reconciling counts, broken `source_row_id` lineage, REVIEW/EXCLUDED leakage, or non-deterministic H2 checksum stops execution.
- PLINK receives canonical `snp_id` only. Missing and duplicate IDs stop; no fallback identifier is invented.
- LD build, ancestry, source, identity, and checksummed BED/BIM/FAM are mandatory and must agree with the governing build.
- EA/OA are never used as VEP REF/ALT. Local VEP requires explicit approved REF/ALT plus registered cache/FASTA identity.
- Precomputed VEP is labelled as precomputed evidence, never as a newly executed VEP run.
- Native and integration outputs must exist and match recorded checksums before success is returned.
- GRCh36 historical evidence cannot authorize the canonical integration path.
