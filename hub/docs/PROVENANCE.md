# Provenance

`RunManifestV2` (V1 for runs before Phase 3B) is the integration envelope; stage-native manifests remain authoritative for detailed scientific operations. Reports link immutable native artifacts rather than recomputing or relabelling them.

Every run records:

- run ID plus created/completed timestamps;
- each Git repository path, commit, branch, dirty state, and status summary;
- checksummed input artifacts and the checksummed configuration artifact;
- reference bundle identities, versions, builds, source URIs, and per-file SHA256 values;
- hardware model, chip, core counts, RAM, OS name/version/build, kernel, Python version, hashed machine ID, execution backend, and (for Ollama) server version and model placement;
- scientific and external tool versions, repository commits, and container digests where used;
- model provider, model/version, local/cloud classification, prompt version, and model parameters;
- ordered `AgentActionV1` records and their linked observations in the run event store;
- every generated artifact URI, role, size, SHA256, producer, and timestamp;
- warnings, errors, and human interventions with reviewer, time, decision, rationale, and scope.

SHA256 values identify bytes, not scientific validity. A valid manifest does not imply a correct build, reference, transformation, or result. Reference manifests additionally require scientific review of assembly accession, contig convention, completeness, and compatibility.

The run registry should be append-only at the event level. Corrections create new artifacts and manifests that reference superseded identities; they do not overwrite history. Secrets, raw credentials, full prompts containing restricted data, and unrestricted environment dumps must not be recorded.

## Phase 2B harmonisation provenance

The harmonisation boundary binds the exact summary-statistics SHA256 approved by `BuildResolutionV1` to the adapter request. It verifies mapping, study, QC, reference-bundle, and required reference artifacts before execution. The reference registry records the observed GRCh37 FASTA/index, dbSNP/index, and chain SHA256 values; checksum identity does not replace independent biological curation.

The authoritative runner records immutable row IDs, pre/post GWASLab statuses, transformation classifications/counts, input/config/output hashes, dbSNP source/version, chain identity, warnings, and row accounting. The integration contract separately identifies full H1 and analysis-ready H2. H2 records H1's complete artifact identity, filtering policy/version, input/retained/excluded/review counts, and provenance. SHA256(H1) and SHA256(H2) are distinct identities; H2 is deterministically reproducible without overwriting H1.

## Phase 2C post-GWAS provenance

The adapter writes `integration_manifest.json` with both full H1 and analysis-ready H2 hashes, H2's parent hash and filtering-policy identity, harmonisation-manifest and build-resolution hashes; governing build; authoritative package commit/dirty state and pin status; adapter commit/dirty state; configuration hash; PLINK version/parameters; LD identity/build/ancestry; VEP mode/version/cache/reference details when available; gene-mapping settings; deterministic prioritisation label; runtime; warnings; and hashes for every generated scientific artifact. `ResultManifestV1` exposes the output artifacts and completed acceptance checks. SHA256 proves byte identity only.

## Phase 2D evidence provenance

`EvidenceRequestV1` links the exact serialized `PostGWASResultV1` hash to each typed target and its originating post-GWAS artifact/field. For every target/source, `EvidenceQueryV1` records the unchanged original query, actual executed query, visible deterministic expansions, expansion method, timestamp, limit, filters, cache status, retrieved stable IDs, and source error.

The adapter retains and hashes native `query.json`, `articles.json`, and `manifest.json`; records the external retriever version, Git commit/dirty state, fixed command arguments, runtime, warnings, and integration repository commit/dirty state; and writes/reloads a checksummed `EvidenceBundleV2`. The bundle preserves all stable publication identifiers, retrieval sources/query IDs, access/content scope, and limitations. No LLM provider/model/prompt exists for the implemented path, and processing location is `NOT_USED`. SHA256 establishes byte identity only; retrieval is not evidence relevance, claim support, biological validation, or causality.

Network provenance: besides PubMed and Europe PMC, the authoritative retriever resolves access metadata for each record with a DOI through OpenAlex. OpenAlex calls are not individual query records; their effect is visible only as `access_status` and limitations (see `EVIDENCE_ADAPTER.md`).

## Phase 3 Supervisor provenance

Each Supervisor step, and each human-review resume, appends one `SupervisorDecisionRecordV1` to `results/<run_id>/supervisor/decisions.jsonl`. A record holds:
- run ID, sequence, step, timestamp, decision kind;
- state-before and state-after SHA256 (each state also saved as `states/state-NNNN.json`);
- the deterministic available-action set;
- the provider call: provider, model (if any), endpoint class, parameters, prompt template ID/version/SHA256, context SHA256, JSON-schema SHA256, and every attempt with its prompt SHA256, exact raw response, typed error, parse error, latency and tokens;
- the parsed `SupervisorProposalV1` and the controller-built `AgentActionV1`;
- the guardrail verdict (rule ID, policy version);
- the dispatched tool and its identity;
- the `AgentObservationV1` and output artifact identities;
- any review request or decision, the terminal reason, and counters.

Prompt side files: before each model-proposed step, the Supervisor writes `supervisor/prompts/step-NNN.json` (`PromptRecordV1`). It holds the full system prompt, the user prompt, the JSON schema, and their SHA256s. Every attempt's `provider_metadata.prompt_record_sha256` is the SHA256 of that file, so a decision can be replayed or re-scored offline.

Provider records (`OllamaProvider`): `supervisor/provider/provider_config.json` (`ProviderConfigV1`: model, pinned digest, base URL, explicit options) and `provider_classification.json` (`ProviderClassificationV1`) are written at start. Classification covers the LOCAL/CLOUD verdict with every signal and its source, the digest, the server version, the Modelfile default parameters and the capabilities. `provider_classification_post_run.json` is written at finalisation. Each attempt's `provider_metadata` records, as flat scalars:
- the requested and effective decoding options (every option is sent explicitly, so effective = requested) next to the model's defaults;
- `think_requested`, plus `thinking_chars` and `thinking_sha256`;
- `done_reason` and the truncation status;
- load time (`load_ms`) separately from prompt evaluation (`prompt_eval_ms`) and generation (`generation_ms`); a duration the server does not report (e.g. the Ollama cloud API, which returns only `total_duration`) is recorded as null, never 0;
- prompt and output token counts;
- the `/api/ps` placement observed after the call (`observed.size`, `observed.size_vram`, `observed.context_length`).

Records are canonical JSON, and each one carries the SHA256 of the previous line. `verify_decision_log()` rejects edits, deletions, reordering and non-canonical lines. The final line is anchored by the run's `SHA256SUMS`, and the persisted state must equal the last record's state-after hash on reopen.

At termination the Supervisor writes `final_report.json`, plus `final_report.md` and `final_report.html`, which are pure renderings of that JSON. It also writes a `RunManifestV2` (`run_manifest.json`) that references the decision log by SHA256. `RunStore.finalize` then writes `manifest.json`, `SHA256SUMS` and the index line. A paused run is not finalized.

**Pre-V2 machine records.** Runs written before `RunManifestV2` (all Supervisor runs up to commit `af7c451`, including the synthetic and Howard validation runs) carry `MachineEnvironmentV1`. In those records:
- `cpu_model` is `platform.processor()`, which is `"arm"` on Apple silicon, not the chip;
- `os_version` is the Darwin kernel release (e.g. `25.3.0`), not the macOS version (e.g. 26.3);
- `machine_id` is a truncated hash of the hostname;
- no hardware model or core split is recorded.

Those manifests still load through `parse_run_manifest()`, but their machine fields should not be cited as hardware or macOS versions.

Reports (`supervisor/report.py`, `supervisor/report_html.py`): `SupervisorReportV1` is assembled only from hash-verified tool contracts, the state, and the verified decision log. Markdown and HTML are pure functions of it: they compute no scientific values, contain no JavaScript or external resources, escape every dynamic string, and never include model-written reasons. Each tool interface carries an operator-declared execution mode (`ToolExecutionModesV1`: REAL / FIXTURE / MOCK). The mode is recorded in the hashed state and in each tool observation, and re-checked on reopen. Any non-REAL run shows "CONTROLLED FIXTURE ORCHESTRATION RUN — NOT A REAL SCIENTIFIC RUN". The report cannot embed the run-manifest or `SHA256SUMS` hashes, because both are written after it and reference it. Instead it records their paths, the decision-log chain status, and artifact re-verification at report time.
