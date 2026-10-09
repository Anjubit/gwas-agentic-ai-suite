# Migration Plan — No Migration Performed

Every phase is reversible because the existing repositories remain untouched and adapters initially read immutable artifacts. Rollback means disabling the new adapter/workflow version and returning to the last accepted artifact contract, never rewriting scientific outputs.

| Order | Source | Destination | Adapter required | Contract | Dependencies | Test gate | Rollback |
|---:|---|---|---|---|---|---|---|
| 1 | Audit plus all authority schemas | `contracts/` | Field-mapping prototypes only | All v1 contracts | Pydantic | Contract review/tests; cross-package fixture validation | Revert contract version before adapters are released |
| 2 | `gwas-build-agent-ready` | build adapter | Implemented in Phase 2A: dataclass result -> `BuildResolutionV1` | BuildResolutionV1 | Resolver, optional references | Contract/metadata/header/unknown/conflict gates pass; real coordinate/reference validation remains open | Disable adapter; retain raw resolver result and run the authority standalone |
| 3 | `gwas-harmonization-main` | same source repository, then harmonisation adapter | Yes | CanonicalSumstatsV1, HarmonisationManifestV1 | GWASLab, FASTA, dbSNP, chain/reference bundle | Prove row-level EA/OA, beta, OR, EAF, REF/ALT and coordinate propagation; validate identifiers/liftover | Do not admit output to canonical registry; retain pre-change runner/results |
| 4 | harmoniser + `gwas-postgwas` | H1→H2 filter plus handoff adapter | Yes | CanonicalSumstatsV1 roles, AnalysisReadyLineageV1 | Both isolated environments | H1/H2 hash, policy, row-count and source-row lineage; explicit build/REF/ALT/rsID semantics | Disable adapter and retain both immutable stage artifacts |
| 5 | `gwas-postgwas` | post-GWAS adapter | Yes | PostGWASResultV1 | PLINK 1.9, VEP/cache/FASTA, ancestry LD panel | Controlled real dataset; independent clump/VEP/output check; checksums | Return to standalone CLI; no result relabelling |
| 6 | `GWASAgent` provenance semantics + `literature-evidence-agent-ollama` structured retriever | evidence package | Implemented in Phase 2D through a fixed non-LLM search adapter | EvidenceRequestV1, EvidenceBundleV2 | PubMed/Europe PMC; no mandatory vector/model dependency | Contract, parser/dedup regression, artifact reload/hash, unsupported-citation tests; live API opt-in remains pending | Disable adapter; retain request, native retrieval artifacts, bundle, and integration manifest |
| 7 | GWASStudyAgent, `gwas-orchestrator`, integrated co-scientist | supervisor/control plane | Yes | AgentActionV1, AgentObservationV1, HumanReviewRequestV1, RunManifestV1 | LangGraph only if justified; provider adapters | Real choose->tool->observe->changed-action trace; invalid action/STOP/retry/review tests | Run deterministic tools standalone; replay event log |
| 8 | integrated PBS/Nextflow prototypes | execution backends | Yes; replace command-bearing job model | JobSpecV1, JobStatusV1, ResultManifestV1 | PBS, Nextflow, locked environment/container | Template allowlist, injection resistance, scheduler lifecycle, expected-output/checksum checks | Disable backend; preserve job dir and scheduler record |
| 9 | existing benchmark scripts/component suites | benchmark harness | Yes | BenchmarkResultV1 | Suite-specific tools/models | Fixed controls, repetition storage, failure retention, no composite score | Keep existing component benchmark isolated |
| 10 | native stage reporters + integrated report design | reporting/release | Yes | RunManifestV1 plus report manifest to define | Jinja/report stack, artifact registry | Reports link exact hashes, surface limitations, no unsupported claim; clean tagged release later | Publish prior accepted report with its manifest |

## Non-negotiable sequence gates

Contracts precede adapters. The harmoniser correction gate precedes any harmoniser-to-post-GWAS claim. Post-GWAS precedes evidence interpretation. Control-plane integration does not convert a failed scientific gate into success. HPC does not begin until local adapter contracts are accepted.

Phase 2A completes only the build adapter contract boundary. Phase 2B must not start until the explicit confidence policy and reference registry are reviewed. Phase 2B should address the harmoniser correction/validation boundary without changing build inference.

## Phase 2B status

The pre-Phase-2B harmoniser was preserved as commit `36950affa1b881c609ef8f992822bc5f034cb343`; corrections are isolated on `phase2b/harmonisation-correction`. The row-identity and corrected-state handoff are implemented in the authoritative repository, and the integration port has completed one locally checksummed governed run. Migration is not complete until pre-commit review is approved and the reference identities receive independent scientific curation.

Phase 2C is frozen at annotated tag `phase2c-validated`. Historical GRCh36 PLINK evidence remains component validation only; canonical GRCh37 PLINK and real VEP validation remain gated on reviewed assets.

Phase 2D is frozen at annotated tag `phase2d-validated`. Structured PubMed/Europe PMC retrieval, target lineage, evidence normalization, query provenance, deduplication, artifact hashing, and citation-corpus/span validation are implemented through an adapter. LLM synthesis, semantic-support evaluation, vector retrieval, Supervisor decisions, and live-network evidence validation are not enabled by this phase.

Phase 3 implements the bounded Supervisor in the hub (`gwas_agentic_ai.supervisor`) without importing legacy orchestration code or LangGraph. GWASAgent and the integrated co-scientist were used as concept sources only. Their self-approval actions and model defaults were deliberately not reused.
