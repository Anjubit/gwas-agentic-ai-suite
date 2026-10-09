# Versioned Contract Catalogue

All models forbid undeclared fields, validate assignment, and reject a schema version other than their declared v1 value. Artifact references require lowercase 64-character SHA256. Every persisted scientific/control contract has either direct provenance or is nested in a provenance-bearing parent.

## BuildResolutionV1

- Required: resolution ID, input artifact, status, confidence, method, gate decision, provenance.
- Optional: resolved build, evidence, reference identities, warnings, diagnostics.
- Enums: status = RESOLVED/UNKNOWN/AMBIGUOUS/CONFLICT/UNSUPPORTED/ERROR; confidence = HIGH/MEDIUM/LOW/NOT_APPLICABLE; build = GRCh36/37/38; gate = PROCEED/HUMAN_REVIEW/STOP.
- Rules: RESOLVED requires a build; every other status forbids asserting one; unresolved/conflicting/failed states cannot PROCEED; current GRCh36 cannot PROCEED.
- Semantics: carries the deterministic resolver decision and raw evidence; it does not infer corrections.

### Phase 2A build-port contracts

- `BuildResolverRequestV1` requires run/resolution IDs, an input path, and an explicit `BuildGatePolicyV1`; metadata, paired typed references, and unchanged resolver options are optional.
- `BuildResolverOptionsV1` defaults to reference coordinate validation and inference (DL-001), with the authority's defaults (`sample_size=10000`, `min_evaluable=1000`, match rate `0.70`, margin `0.10`) and no claim of calibration. When either is on, `BuildResolverRequestV1` requires both references.
- `BuildReferenceInputV1` binds a local path to `ReferenceIdentityV1`; its build must match and GRCh36 is rejected. Optional checksum verification compares the file with the registered artifact.
- `BuildGatePolicyV1` requires an explicitly named set of proceed confidences and supports only GRCh37/38. It rejects `LOW` and `NOT_APPLICABLE`, and has no hidden confidence cutoff. Resolver `requires_review` always maps to `HUMAN_REVIEW`.
- `BuildGateResultV1` is exactly ALLOW_NEXT_STAGE, HUMAN_REVIEW_REQUIRED, or STOP; the review outcome requires a typed request.

## CanonicalSumstatsV1

- Required: dataset/artifact identity, artifact role, record-schema version, format, counts, columns, explicit build, effect measure, source artifacts, provenance.
- Optional: `analysis_ready_lineage`, forbidden for full artifacts and required for analysis-ready artifacts.
- Rules: included + excluded + review counts equal total; a dataset has one build. `ANALYSIS_READY` requires zero excluded/review rows, included = total, reconciled filtering counts, and a parent full artifact present in source artifacts. See `CANONICAL_SCHEMA.md`.
- Semantics: manifest for a large immutable table, not an in-memory dataframe embedded in control state.

## HarmonisationManifestV1

- Required: harmonisation ID, status, input, full build resolution, input/output build, tool, provenance.
- Optional: full canonical, analysis-ready canonical, rejected/review artifacts, transformation summaries, references, warnings/errors.
- Enums: transformation = swap, complement, swap+complement, beta flip, OR inversion, EAF inversion, liftover, rsID reconciliation.
- Semantics: records claimed deterministic transformations; acceptance still requires Phase-2 row-level propagation validation.

### Phase 2B harmonisation-port contracts

- `HarmonisationRequestV1` requires the full governing `BuildResolutionV1`, exact input/config/reference paths, checksummed reference identities, isolated output directory, and a constrained output prefix.
- `HarmonisationPort` returns `HarmonisationManifestV1`; callers never import GWASLab or implementation-specific dataframe objects.
- The current adapter authorizes only resolved/proceed GRCh37 input whose SHA256 equals the resolver input hash.
- The adapter invokes one fixed runner with structured arguments, reloads H1, validates unique row identities and required fields, refuses passing reference mismatches, verifies the authority's filtered subset, and emits a deterministic H2 with explicit parent/policy lineage.
- `CanonicalSumstatsV1` row counts separate included, excluded, and human-review records; the categories are mutually exclusive and sum to total rows.

## PostGWASResultV1

`PostGWASRequestV1` binds the exact H2 analysis-ready artifact, a harmonisation manifest naming both H1 and H2, serialized `HarmonisationManifestV1`, serialized `BuildResolutionV1`, configuration, checksummed references, and isolated output directory. The adapter validates both artifacts and their lineage, but executes only on H2. It returns `PostGWASExecutionV1`, containing `PostGWASResultV1`, `ResultManifestV1`, and the written integration manifest. The request is a deterministic tool contract, not an agent action.

- Required: analysis ID, status, canonical input, build, requested operations, provenance.
- Optional: ancestry, LD/annotation references, completed operations, loci/annotation/gene/ranking artifacts, tools, warnings/errors/limitations.
- Operations: PLINK clumping, locus construction, VEP, positional mapping, deterministic ranking.
- Rules: requested clumping requires ancestry and an LD reference identity.
- Semantics: deterministic prioritisation outputs, never causal probabilities.

## EvidenceBundleV1 (frozen Phase-1 stub)

- Required: bundle ID, research question, retrieval queries, provenance.
- Optional: evidence items, claim links, tools, prompt version, warnings.
- Evidence item requires source, stable source ID, title, query, retrieval timestamp, and access scope; metadata and content artifact are optional.
- Claim status = SUPPORTED/PARTIALLY_SUPPORTED/UNSUPPORTED/INSUFFICIENT_EVIDENCE/NOT_ASSESSED. Supported/partial claims require evidence IDs. Citation identity and semantic support are independent.
- `EvidenceBundleV1`, `EvidenceItemV1`, `ClaimEvidenceLinkV1`, `CitationValidation` and `EvidenceSource` keep their pre-Phase-2D schema. No producer emits V1 and no conversion to V2 exists.

## EvidenceRequestV1 and EvidenceBundleV2 (Phase 2D)

`EvidenceRequestV1` binds a successful `PostGWASResultV1` and its checksummed serialized artifact to typed gene/locus/variant/phenotype targets, requested sources, query policy/version, and provenance. Non-phenotype targets require a source artifact and field; the adapter additionally proves that artifact is a named post-GWAS output and that the exact target identifier occurs in it.

`EvidenceBundleV2` (`evidence_bundle.v2`) requires a bundle/logical-artifact identity, research question, nested request, original retrieval queries, per-source `EvidenceQueryV1` records, and provenance. It may contain deduplicated `EvidenceItemV2` (`evidence_item.v2`) records, `ClaimEvidenceLinkV2` (`claim_evidence_link.v2`) claim links, raw native artifacts, retrieval tools, warnings, and optional later prompt metadata.

- Access scope is `TITLE_ONLY`, `ABSTRACT`, `FULL_TEXT`, `PREPRINT`, or `METADATA`. Abstract/full-text labels require corresponding content; an OA URL is not full text.
- Query records preserve original and executed queries, all expansions, expansion method/provider/model, source, timestamp, identifiers, limit, filters, cache state, and error.
- Evidence records preserve stable identifiers, all retrieval sources/query IDs, bibliographic metadata, content scope, access status, peer-review state, limitations, and citation-identity state.
- Citation identity uses `CitationIdentityStatus`: `CITATION_RETRIEVED`, `CITATION_SOURCE_AVAILABLE`, `CITATION_NOT_IN_CORPUS`, or `NOT_CHECKED`.
- Claim status is `SUPPORTED`, `PARTIALLY_SUPPORTED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`, or `NOT_ASSESSED`. Citation identity and semantic support are independent.
- Every cited evidence ID must exist in the retrieved bundle. Span-bearing claims require literal retrieved spans. A `CLAIM_SUPPORT_VALIDATED` assertion also requires evaluator identity; the contract does not itself claim entailment.
- LLM processing location is explicit: `NOT_USED`, `LOCAL`, or `EXTERNAL_CLOUD`.

## AgentActionV1 and AgentObservationV1

- Action required: IDs, sequence, allowlisted action, requester, reason, input contract, timestamp. Artifact IDs, typed parameters, and prompt version are optional.
- Observation required: IDs, status, timestamps, provenance. Tool/output/artifacts/result/warnings/errors/retryable are optional as appropriate.
- Action enum is exactly the registry documented in `ACTION_SPACE.md`.
- Rules: unknown fields fail; nested command/cmd/shell/argv/script/executable parameter keys fail; policy supplies currently available actions.

## HumanReviewRequestV1

- Required: IDs, reason, summary, blocking flag, at least one bounded option, timestamp, requester, provenance.
- Optional: requested action and supporting artifacts.
- Reasons cover unknown/ambiguous/conflicting build, reference mismatch, invalid canonical schema, missing ancestry/reference, repeated failure, unsupported claim, and policy exception.
- Semantics: a review request pauses authorization; it does not itself approve a scientific operation.

## Phase 3 Supervisor contracts (`contracts/supervisor.py`)

All are new V1 contracts. No existing contract was changed.

- `SupervisorProposalV1`: the only provider output. It has `action`, `input_artifact_ids` (registered-ID pattern, at most 16, unique), a bounded `reason` (≤500 characters, recorded, never executed) and an optional `review_reason` (only with REQUEST_HUMAN_REVIEW). Extra fields fail.
- `SupervisorPolicyV1`:
  - holds the allowlist (Phase 3-prohibited actions are rejected), the pipeline transition table with required/optional input roles, the step/retry/repeat/block limits, the complete review-gate table (non-waivable gates cannot allow `APPROVE_CONTINUE`), the evidence target policy, the prompt template identity, provider parameters/timeout, and cloud approval;
  - lives in `configs/supervisor_policy.yaml`.
- `SupervisorStateV1`: frozen structured memory. It holds the stage, step, artifact registry and current roles, stage results and open gate, actions, observations, guardrail decisions, pending review, review requests/decisions, approvals, warnings/failures, counters, and terminal reason. Invariants tie terminal stages to reasons and AWAITING_HUMAN_REVIEW to a pending review.
- `StageResultV1`, `PendingReviewV1`, `ApprovalGrantV1`, `SupervisorCountersV1`, `SupervisorGuardrailDecisionV1`: supporting records.
- `HumanReviewDecisionV1`: an external decision (`APPROVE_CONTINUE | PROVIDE_NEW_INPUT | STOP`) bound to a review ID and paused-state SHA256. Reserved reviewer namespaces are rejected, and new inputs are allowed only with PROVIDE_NEW_INPUT.
- `ProviderAttemptV1`, `ProviderCallRecordV1`, `SupervisorDecisionRecordV1`: provenance. Raw responses are stored without whitespace stripping.
- `SupervisorReportV1`: deterministic report assembled from contracts.
- `StructuredGenerationRequestV1/ResultV1` (`llm/provider.py`): the provider transport contracts.

`EvidenceBundleV2` is the evidence output of `SEARCH_LITERATURE`. The action keeps its existing name; renaming it to SEARCH_EVIDENCE would change the `AgentActionName` vocabulary and require `AgentActionV2`.

## RunManifestV1

- Required: run/timestamp, at least one Git state, at least one input, config artifact, machine environment.
- Optional: completion time, references, tools/models, actions, artifacts, warnings/errors/interventions.
- Git state includes repository, commit, dirty flag, branch/status; machine includes OS, CPU, RAM, Python, backend; models include provider/version/prompt/parameters/local-cloud classification.
- Semantics: integration envelope linking immutable stage manifests.

## RunManifestV2 and MachineEnvironmentV2

- `RunManifestV2` has the same fields as V1, with `machine: MachineEnvironmentV2`. The Supervisor writes V2 for new runs. `parse_run_manifest()` loads either version according to its `schema_version`, and an unknown version raises `UnknownRunManifestVersionError`.
- `MachineEnvironmentV2` fields:
  - a hashed machine ID (`machine_id_sha256` of the IOPlatformUUID, or of the hostname as a fallback, with its source);
  - the hardware model (`hw.model`) and chip (`machdep.cpu.brand_string`);
  - architecture, and physical, logical, performance and efficiency core counts;
  - RAM;
  - OS name, product version and build (`sw_vers`), and the kernel separately;
  - Python version and implementation;
  - the Ollama server version and `/api/ps` placement (`OllamaPlacementV1`) when an Ollama provider was used.
- Probes are fixed read-only executables with a 5 s timeout. A failed probe leaves the field `None` and lists it in `unavailable_fields`; nothing is guessed.
- `BenchmarkResultV1` still uses `MachineEnvironmentV1` (unchanged).

## BenchmarkResultV1

- Required: run/case IDs, suite, timestamps, all harness controls, at least one independently named metric, provenance.
- Optional: predefined-gate result, failure reason, raw artifacts.
- Suites = SCIENTIFIC/AGENT/MODEL/COMPUTE/END_TO_END; metric direction = higher/lower/target/descriptive.
- Controls include dataset, optional truth set/model/seed, prompt, tools, config, timeout, retry limit, allowed actions, machine, and backend. No composite AI-accuracy field exists.

## JobSpecV1, JobStatusV1, ResultManifestV1

- Job required: IDs, allowlisted workflow/version/backend, inputs, parameter-schema ID, expected outputs, resources, environment, creator/time, provenance; references/parameters may be empty only where workflow validation permits.
- Workflow = harmonisation/post-GWAS/scientific-validation/compute-benchmark; backend = local/Nextflow-local/PBS-Nextflow.
- Rules: no command fields exist and command-like keys are rejected recursively from parameters. A Phase-2 workflow-specific schema must validate parameters before submission.
- Status records scheduler lifecycle and errors. Result records status, outputs/contracts, tool versions, checks, warnings/errors, completion time, and provenance.
