# Phase 2D Report — Literature and Evidence Integration

Date: 2026-10-01
Status: approved at the Phase 2D review gate; frozen at annotated tag `phase2d-validated`

## 1. Preservation and repository audit

Phase 2D began from frozen Phase 2C commit `6db2b36ef61e645954df3b59bef69658de2bf60d` and annotated tag `phase2c-validated`. Work is isolated on `phase2d/evidence-integration`. Phase 2A–2C history was not rewritten.

| Repository | Branch / commit observed | State | Role and finding |
|---|---|---|---|
| `<GWASAGENT_PROTOTYPE_ROOT>` | `refactor/modular-langgraph-workflow` / `df3140c396e8dfcd620ec8e25ff355d5417bbd30` | clean | Strongest existing PubMed workflow, citation-provenance validator, semantic-support evaluator, and vector/chunking implementation |
| `<REPO_ROOT>/literature` | `main` / `84899f04bc002b4daf45d1afc4e03d2624725128` | clean | Best reusable tested structured multi-source retriever; selected retrieval authority |
| `<GWASAGENT_PROTOTYPE_ROOT>/gwas-coscientist-integrated` | `main` / `33a94f24ce89cc9db4242d0c07523d9d2ddb72b6` | clean | Thin evidence schema/lexical validator and provider-boundary reference; not retrieval authority |
| `<PUBMED_RAG_PROTOTYPE_ROOT>` | `hybrid-retrieval` / `fee069129593ae7d3a6daf75be67f38e2bbc072b` | dirty before and after audit | Fixed-query/model/Chroma prototype with no test suite; reference only. Existing modified/untracked data, scripts, docs, GUI, and result files were not touched. |

No audited source repository was modified. The dirty Project 2 worktree is preserved exactly as concurrent/pre-existing work for this phase.

## 2. Component comparison and authority decisions

### GWASAgent

- `scripts/retrieve_pubmed_evidence.py` builds gene/trait queries, calls NCBI E-utilities, parses PubMed XML, writes tabular/JSON provenance, and treats co-occurrence cautiously.
- `src/gwas_agent/tools/provenance.py` explicitly separates citation traceability from retrieval relevance, semantic support, biological support, and causality. Its claim-to-retrieved-record concepts are the Phase 2D validation authority.
- `src/gwas_agent/tools/semantic_support.py` has evidence-unit prompts and strict structured normalization, but its CLI supports only Ollama. It is not integrated because final model/provider evaluation is out of scope.
- The vector scripts have explicit source schemas, deterministic chunk IDs, configurable embedding models, manifests, and validation. They are retained as optional future reuse, not made a mandatory retrieval dependency.

### literature-evidence-agent-ollama

- Package version `0.2.0`, CLI `litagent`.
- `execute_search()` queries PubMed and Europe PMC and optionally arXiv, normalizes `Article` models, merges duplicates, resolves access metadata, and writes `query.json`, `articles.json`, and `manifest.json`.
- Deduplication uses DOI, PMID, PMCID, arXiv ID, then normalized-title similarity.
- Query expansion is deterministic and preserves the base query, but the current runner executes only `expanded[0]`.
- No validated cache is implemented.
- LLM synthesis/provider code exists, but the Phase 2D adapter invokes only `search`; it never invokes `ask`.
- Its existing repository suite produced 19 passing tests during read-only audit.

### Rejected as authorities

- The integrated co-scientist implementation has useful interfaces but weaker retrieval/provenance coverage and does not supersede the two selected sources.
- Project 2 hard-codes important retrieval/model choices, has no tests, and has a dirty evolving worktree. Its Chroma/hybrid retrieval work is not suitable as the release boundary without separate stabilization.
- Simple adapters that shell to a CLI and capture only stdout were rejected because they do not validate native artifacts, target lineage, or checksums.

## 3. Implemented retrieval architecture

`EvidencePort` is the stable interface. `AuthoritativeEvidenceAdapter` validates `EvidenceRequestV1`, invokes the existing retriever through its fixed non-LLM search command, validates and retains native artifacts, normalizes records, performs conservative stable-identifier deduplication across target searches, and emits a reload-validated `EvidenceBundleV2` plus an integration manifest.

The allowed source set is currently exactly PubMed plus Europe PMC because the selected CLI always searches both. Requests for a subset, arXiv, filters, cache, no expansion, or LLM expansion fail closed rather than silently changing behavior.

## 4. Contracts

### EvidenceRequestV1

The request records request/originating analysis identity, the complete successful `PostGWASResultV1`, its exact serialized artifact/hash, one or more typed targets, explicit sources, query policy/version, and provenance. Gene/locus/variant targets require a named source artifact and field. At runtime that artifact must be one of the post-GWAS result's outputs, must pass SHA256/size checks, and must contain the exact target identifier.

### EvidenceQueryV1

Each target/source record includes the original query, actual executed query, all recorded expansions, expansion method/provider/model, search timestamp, stable result IDs, retrieval limit, filters, cache state, and error. The original query cannot be invisibly rewritten.

### EvidenceItemV2

Items preserve PMID, PMCID, normalized DOI, source(s), source identity, title, authors, journal, year, abstract, record URL, retrieval query IDs, timestamp, content/access scope, peer-review state, citation identity state, and limitations.

### EvidenceBundleV2

The bundle binds the post-GWAS result to the request, queries, deduplicated records, optional claims, raw artifacts, retrieval tools, LLM processing location, warnings, and provenance. Its physical artifact receives an independent SHA256 in `EvidenceExecutionV1` and the integration manifest.

### Contract versioning (V1 frozen, V2 introduced)

The first Phase 2D draft changed the committed Phase-1 `EvidenceBundleV1`, `EvidenceItemV1`, `ClaimEvidenceLinkV1` and `CitationValidation` in place while keeping their `schema_version` strings. It added required fields, turned the free-text `access_scope` into an enum, replaced `VALID`/`INVALID` with corpus-relative citation states, and added `ARXIV` to `EvidenceSource`. The repository convention requires a new V2 class for any breaking change, so this was found at the pre-commit review gate and corrected before any commit.

| Contract | Version | Reason |
|---|---|---|
| `EvidenceBundleV1` (`evidence_bundle.v1`) | V1, restored byte-identical to `phase2c-validated` | Frozen Phase-1 stub |
| `EvidenceItemV1` (`evidence_item.v1`) | V1, restored | Frozen Phase-1 stub |
| `ClaimEvidenceLinkV1` (`claim_evidence_link.v1`) | V1, restored | Frozen Phase-1 stub |
| `CitationValidation`, `EvidenceSource`, `ClaimSupport` enums | unchanged | `ARXIV` was removed again; the adapter rejects arXiv records directly |
| `EvidenceBundleV2` (`evidence_bundle.v2`) | new V2 | New required `bundle_artifact_id`, `evidence_request`, `query_records`; raw artifacts, LLM processing location, corpus/span validators |
| `EvidenceItemV2` (`evidence_item.v2`) | new V2 | New required `sources`, `retrieval_query_ids`; enum access scope; PMID/PMCID/abstract/peer-review fields; scope/content validators |
| `ClaimEvidenceLinkV2` (`claim_evidence_link.v2`) | new V2 | Adds citation status and validation level, with span/evaluator rules |
| `CitationIdentityStatus` | new enum | Corpus-relative citation states used only by V2 |
| `EvidenceTargetV1`, `EvidenceQueryPolicyV1`, `EvidenceRequestV1`, `EvidenceQueryV1` | V1 | New in Phase 2D; there is no earlier version, so V1 is correct |
| Supporting enums (`EvidenceTargetType`, `EvidenceAccessScope`, `PeerReviewStatus`, `QueryExpansionMethod`, `CacheStatus`, `LLMProcessingLocation`, `ClaimValidationLevel`) | new | Additive |

Compatibility implications: the `contracts/evidence.py` diff against `phase2c-validated` is purely additive. No V1 evidence artifact was ever produced or persisted (`results/` and `benchmarks/` contain none), and no producer emits V1. Because `schema_version` is validated, a V2 artifact is rejected by V1 and the reverse, so neither can be misidentified. No V1→V2 conversion is provided, because there is no V1 data to migrate. The action registry's evidence entries now name `EvidenceBundleV2`.

## 5. Query provenance and deduplication

The adapter verifies that native `query.json` retains the original query and records all deterministic expansions. It accurately records that only the unchanged base query was executed. No provider/model is recorded because no LLM expansion occurs.

The authority performs its own multi-source deduplication. The integration layer additionally uses exact stable identity across target runs: PMID, then PMCID, normalized DOI, arXiv ID, then exact normalized-title SHA256. All retrieval sources and query IDs survive a merge. Approximate title matching is not repeated at the integration boundary.

## 6. Citation and evidence-span validation

The following levels remain distinct:

- citation retrieved/source available;
- citation absent from corpus;
- claim has a literal evidence span;
- support validated by an identified evaluator;
- support uncertain;
- unsupported.

A claim citing an evidence ID outside the bundle fails contract validation. A span-bearing claim fails unless every span occurs literally in the cited record's title, abstract, or retrieved evidence text. `CLAIM_SUPPORT_VALIDATED` additionally requires evaluator identity. These are structural provenance safeguards; no semantic entailment mechanism was run or claimed.

## 7. Access and evidence semantics

Records with a retrieved abstract are `ABSTRACT`; records without one are `TITLE_ONLY`. Explicit preprints are `PREPRINT`. `FULL_TEXT` requires actual text/content artifact. The external retriever resolves OA/full-text links but does not download full text in `execute_search()`, so an OA status is retained as access metadata and limitation, never relabelled full-text evidence. Ordinary PubMed/Europe PMC records remain `NOT_DETERMINED` for peer-review status unless explicitly known.

## 8. LLM and privacy boundary

No LLM is used. `llm_processing_location` is `NOT_USED`; there is no model, provider, prompt, temperature, LLM transmission, or semantic-support claim. The external retriever's Ollama/cloud modules are not called. Live PubMed/Europe PMC retrieval nevertheless transmits the configured query to those external literature services; sensitive-query policy remains necessary. A later optional synthesis interface must be provider-independent and must explicitly classify local versus external/cloud processing before private inputs can leave the local environment.

## 9. RAG/vector-store decision

Direct structured identifier/metadata/abstract retrieval is sufficient for the current evidence boundary. ChromaDB and embeddings are not dependencies of Phase 2D. The stronger `GWASAgent` vector implementation remains a possible later mechanism, subject to explicit source hashes, chunk policy, deterministic chunk IDs, embedding model/revision, collection identity, similarity metric, top-k, persistence, and reproducibility tests.

## 10. Failure behavior

- Failed post-GWAS artifact/hash/contract or target lineage: fail before network invocation.
- Unsupported source/policy/cache/filter: fail closed.
- CLI failure: typed execution error.
- Malformed/missing artifacts, query/source/count/timestamp discrepancy: typed artifact error.
- All governed sources fail with no records: typed execution error; no fabricated replacement.
- Partial source failure: preserved source error and warning; existing records remain attributable.
- Legitimate zero results: valid empty bundle with explicit warning, not a negative biological finding.
- Missing abstract: title-only evidence.
- Unsupported/invented citation: rejected from the governed bundle.
- LLM failure: not applicable to the default Phase 2D retrieval path.

## 11. Provenance and artifacts

A successful run writes `evidence_request.json`; per-target native `query.json`, `articles.json`, and `manifest.json`; `evidence_bundle.json`; and `evidence_integration_manifest.json`. It records source/result IDs, request and post-GWAS hashes, all artifact SHA256/size values, tool version/repository/commit/dirty state, adapter commit/dirty state, fixed argument vector, timestamp/runtime, warnings, and explicit no-LLM state. SHA256 establishes byte identity only.

## 12. Tests and validation

Phase 2D-specific deterministic results at the review gate:

- contract: 6 passed;
- regression: 14 passed (2 retrieval-mapping + 12 contract-versioning);
- integration/artifact-level: 7 passed;
- live retrieval: 0 passed, 1 explicitly skipped pending opt-in/network;
- LLM/agent: 0 executed because Phase 2D invokes no LLM or agent.

Complete repository suites, reported separately:

- contract: 52 passed, 0 skipped;
- regression: 23 passed, 0 skipped;
- integration: 74 passed, 21 skipped for previously documented external build/harmonisation inputs;
- real/scientific: 3 passed, 7 skipped, including the new live-evidence opt-in skip and existing build/PLINK/VEP reference gaps;
- existing agent-contract tests: 3 passed;
- aggregate execution count for software health only: 155 passed, 28 skipped without external tool environments; 174 passed, 9 skipped with the build-agent, harmoniser and reference environments configured. This is not a scientific accuracy score.
- `git diff --check` and whitespace checks of untracked files: clean.

The contract-versioning regression tests pin the original V1 field sets, enum members, free-text V1 access scope and an exact V1 serialization. They prove that a V2 adapter artifact reports `evidence_bundle.v2`/`evidence_item.v2`, is rejected by `EvidenceBundleV1` (and V1 is rejected by V2), and fails closed when `evidence_request`, `query_records`, `bundle_artifact_id` or `provenance` is missing. They also check that write → reload → validate → re-serialize keeps the SHA256 recorded in the integration manifest. The V1 pins fail against the original in-place mutation.

The complete repository suite result is recorded at the final review gate. The controlled artifact-level test performs request -> external CLI-compatible fixture -> native artifacts -> bundle write -> reload -> content assertions -> bundle SHA256 -> manifest SHA256 binding. A duplicate PubMed/Europe PMC publication is merged by PMID, PMID/PMCID/DOI survive, an OA link remains abstract-only, and query provenance survives. An invented PMID and a fabricated evidence span are both rejected.

Fixture-driven tests validate contracts and integration behavior, not biological truth or live-service availability. No live API retrieval is reported as biological validation.

## 13. Files added or changed

- evidence request/query/item/bundle contracts and public exports;
- evidence port, adapter, typed errors, and validation helpers;
- contract, regression (including `tests/regression/evidence/test_evidence_contract_versions.py`), integration, and explicitly skipped live tests;
- `orchestration/actions.py` evidence contract names updated to `EvidenceBundleV2`;
- `docs/EVIDENCE_ARCHITECTURE.md` and `docs/EVIDENCE_ADAPTER.md`;
- contract, architecture, guardrail, migration, provenance, README, and this report documentation.

## 14. Scientific and engineering limitations

- PubMed/Europe PMC availability and changing upstream records make live retrieval time-dependent.
- Deterministic expansion alternatives are recorded but not executed by the selected authority.
- No API-response cache, query filters, full-text fetch, peer-review verification, relevance adjudication, semantic entailment, or evidence-quality score is integrated.
- Title/abstract evidence cannot establish causality, and publication presence/absence is not a biological conclusion.
- Stable-ID deduplication reduces duplicate records but does not prove two identifier-poor records are distinct studies.
- Live retrieval, LLM synthesis, semantic support, and vector retrieval remain separate validation tasks.
- Existing Phase 2C PLINK/VEP scientific validation gaps remain unchanged.
- Cross-cutting technical debt, not fixed in Phase 2D: the retriever `subprocess.run` (`tools/evidence/adapter.py`) has no timeout, so a stalled network request can block indefinitely. The harmonisation and post-GWAS adapters share the gap (see audit finding m2). It is to be fixed across all adapters in one separate change, with a configured timeout mapped to a typed execution error.

## 15. Recommended next step

The Phase 2D evidence-boundary diff was reviewed and committed. A later, separately approved phase should define a provider-independent bounded synthesis and claim-support validation interface, with fixed evidence-only inputs, explicit local/cloud privacy controls, structured-output failure handling, and model evaluation. It must not be conflated with the Supervisor or treated as biological validation.
