Part of gwas-agentic-ai-suite; see root README.

# GWAS Agentic AI

This repository is the **Phase-1 architectural foundation** for a Master's research project on bounded, tool-grounded agentic AI for GWAS and post-GWAS analysis. It defines contracts, safety boundaries, provenance, execution boundaries, benchmark plans, and migration gates. It is not an end-to-end scientific pipeline and is not production-ready.

## Intended architecture

The target flow is study/input selection -> genome-build resolution -> harmonisation -> post-GWAS analysis -> literature retrieval -> evidence-grounded interpretation -> validation/critic -> research report.

Scientific calculations remain deterministic. An LLM may inspect structured state, select an allowlisted action, invoke an approved adapter, observe a structured result, request review, and synthesize evidence. It may not alter alleles, coordinates, statistics, thresholds, references, or construct arbitrary shell commands.

## Existing authorities (not copied here)

| Capability | Existing source | Phase-1 decision |
|---|---|---|
| Build resolution | `<REPO_ROOT>/build-resolver` | Adapter target; validate thresholds |
| Harmonisation | `<REPO_ROOT>/harmoniser` | Phase 2B correction branch under pre-commit review |
| Post-GWAS | `<REPO_ROOT>/postgwas` | Adapter target; requires canonical handoff and live validation |
| Study selection/evidence | `<GWASAGENT_PROTOTYPE_ROOT>` | Reuse behind contracts after repository stabilization |
| Additional retrieval | `<REPO_ROOT>/literature` | Selectively merge tested retrieval functions |
| Deterministic build/harmonisation orchestration | `<GWAS_ORCHESTRATOR_ROOT>` | Reuse through an adapter |
| Control-plane design | `GWASAgent/gwas-coscientist-integrated` | Architecture source, not proof of real end-to-end execution |
| LLM benchmark seed | `GWASAgent/scripts/benchmark_llm_models.py` | Adapt to the benchmark contract later |

## Implemented in this repository

- Pydantic v2 versioned contracts for build, canonical summary statistics, harmonisation, post-GWAS, evidence, agent actions/observations, human review, execution, provenance, and benchmarks.
- A declarative bounded action registry.
- Architecture-level build gate and contract tests.
- Documentation, ADRs, scientific validation specifications, and a no-migration migration plan.
- Phase 2A read-only `BuildResolverPort` and adapter around the authoritative `gwas-build-agent` 1.1.0 implementation.
- Deterministic build gating and typed human-review output. No LLM is involved in build inference or gating.
- A provenance-bearing build truth-set registry and per-fixture deterministic benchmark records.
- A Phase 2B `HarmonisationPort` and fail-closed adapter for the authoritative GRCh37 runner.
- Immutable row-identity, transformation, and harmonisation truth-set specifications; real GRCh37 component regression tests are maintained in the authoritative repository.
- An explicit two-artifact harmonisation boundary: immutable full H1 for PASS/REVIEW/EXCLUDED accounting and byte-deterministic analysis-ready H2 for downstream PASS rows, with parent/hash/policy lineage.
- A Phase 2C `PostGWASPort` and fail-closed adapter for the authoritative deterministic `gwas-postgwas` CLI, including H1/H2 lineage, explicit canonical `snp_id`, build/ancestry/reference, REF/ALT, governing-contract, and artifact-hash gates.
- A Phase 2D `EvidencePort` and fail-closed adapter for the existing structured PubMed/Europe PMC retriever, with post-GWAS target lineage, query provenance, stable-ID deduplication, content-scope semantics, checksummed artifacts, and citation-corpus/span validation. This path invokes no LLM.
- A Phase 3 bounded Supervisor: a deterministic router, ordered guardrails (G1–G14), fixed tool dispatch, persisted human review with `resume()`, deterministic reporting, hash-chained decision provenance, and a provider-independent `LLMProvider` interface with scripted, replay and deterministic-baseline providers. An **experimental** `OllamaProvider` (local models; cloud tags classified CLOUD and blocked unless explicitly approved under G14) is integrated with a pinned digest, explicit decoding options and fail-closed output handling. No model is selected as a default, and it is evaluated only in the B1 decision benchmark (`docs/validation/BENCHMARK_B1.md`).

## Running a Supervisor session (`scripts/run_agent.py`)

A thin wrapper over the existing Supervisor loop. It uses the **real** build, harmonisation, post-GWAS and evidence
adapters (execution mode REAL) and refuses to start, naming the missing item, if a required environment variable,
input or reference is absent.

```bash
# Tool roots and references (example values for a local checkout)
export GWAS_BUILD_AGENT_ROOT=../gwas-build-agent-ready
export GWAS_HARMONISER_ROOT=../gwas-harmonization-main GWAS_HARMONISER_PYTHON=../gwas-harmonization-main/.venv/bin/python
export GWAS_HARMONISATION_REFERENCE_ROOT=../gwas-harmonization-references
export GWAS_POSTGWAS_ROOT=../gwas-postgwas GWAS_POSTGWAS_PYTHON=../gwas-postgwas/.venv/bin/python
export GWAS_POSTGWAS_REFERENCE_ROOT=<post-GWAS reference root> GWAS_PLINK=<path to plink 1.9>
export GWAS_LITERATURE_ROOT=../literature-evidence-agent-ollama GWAS_LITERATURE_PYTHON=../literature-evidence-agent-ollama/.venv/bin/python
export GWAS_BUILD_HOWARD_INPUT=<path to Howard_2019_test.tab>   # used by the Howard run config

# Deterministic baseline, production policy
.venv/bin/python scripts/run_agent.py configs/run_configs/howard2019/howard2019_10k.yaml \
    --provider baseline --run-id howard-baseline-1 --results results/agent

# Local Ollama model, benchmark scope (build -> harmonise -> validate -> report)
.venv/bin/python scripts/run_agent.py configs/run_configs/howard2019/howard2019_10k.yaml \
    --provider ollama --model qwen3:4b --run-id howard-qwen3-4b-1 --results results/agent \
    --policy scripts/benchmark/supervisor_policy_benchmark_bhvr.yaml
```

- `--policy` defaults to `configs/supervisor_policy.yaml` (production). Under it, RUN_POST_GWAS fails closed because no
  VEP/precomputed annotation is configured.
- `--provider ollama` pins the model's digest from `/api/tags` at start and re-verifies it at finalisation. A model
  classified CLOUD is stopped by guardrail G14 unless `--allow-cloud --approval-ref <ref>` is given.
- The script prints the final status, the FINAL report path, the run manifest path and the decision log path. Run IDs
  are never reused.

## Not yet integrated

The existing build resolver is integrated through a read-only adapter; its thresholds are not scientifically calibrated by this work. One governed GRCh37 harmonisation run used locally checksummed assets that are not yet independently curated. Phase 2C is frozen, while real canonical GRCh37 PLINK and real local VEP validation remain pending compatible reviewed assets. Phase 2D integrates structured PubMed/Europe PMC retrieval using deterministic fixtures and artifact-level validation; live APIs, semantic claim-support evaluation, LLM synthesis, and vector retrieval have not been validated or enabled. The Ollama model provider is experimental; no Critic, Nextflow workflow or PBS submitter is integrated. The Supervisor's end-to-end validation uses fixtures and scripted providers, plus the B1 decision benchmark with fixture tools. MAGMA, LDSC/S-LDSC, TWAS, PWAS, colocalisation, SuSiE, FINEMAP, Mendelian randomisation, PRS, and AlphaGenome are not part of this release scope.

## Scientific limitations carried forward

Phase 2B demonstrates GRCh37 artifact-level propagation of EA/OA, beta, OR, EAF and Z for controlled cases. Complement-only and swap-plus-complement reference-backed loci remain pending, as does an approved beta/OR consistency tolerance. Derived GRCh38 coordinates have not been revalidated against a verified GRCh38 reference and must not be treated as full GRCh38 harmonisation. The build resolver's thresholds and first-N-row sampling require validation. Post-GWAS clumping depends on ancestry-matched LD references, and its ranking is transparent prioritisation rather than a causal probability. Literature identifier validity is not proof that a claim is entailed.

## Benchmark categories

Scientific, agent, model, and compute benchmarks are independent. Results must not be collapsed into one “AI accuracy” score. See `docs/BENCHMARKING.md`.

## Development status

Phase 2C is frozen at `phase2c-validated`. Phase 2D literature/evidence integration is frozen at `phase2d-validated`. Build resolution, harmonisation, and post-GWAS remain deterministic/external scientific tools. Evidence retrieval is external structured retrieval, not an autonomous agent. Phase 3 (bounded Supervisor) is implemented on `phase3/ai-supervisor`; the experimental Ollama provider and provenance V2 are at `phase3b-validated`. A first model decision benchmark (B1) exists; Critic and HPC phases have not started.
