# Development history

> Copied from the thesis notes (`gwas-agentic-ai-thesis`, file `thesis/notes/DEVELOPMENT_LINEAGE.md`,
> working copy of 2026-10-12; last committed as `cfdf83a` with a small uncommitted edit). It describes how the
> prototypes led to the final design. Paths starting with `~/` are the author's original
> repository locations; in this suite the final repositories are the folders `hub/`,
> `build-resolver/`, `harmoniser/`, `postgwas/` and `literature/`.

# Development lineage of the GWAS agentic-AI thesis system

**Audit date:** 2026-10-09
**Method:** read-only inspection of source code, READMEs, documentation, Git history and file names/metadata. Large study and reference files were not opened. No summary-statistics rows were inspected or copied. Git periods below are first/last commit dates on the inspected history; non-Git periods are approximate file modification-date ranges and may reflect copying rather than creation.

This note distinguishes **direct evidence** (an explicit migration note, ADR, decision log, import or matching named implementation) from **conceptual influence** (the final design retains an idea but does not import the old implementation). Similar names alone are not treated as proof of code ancestry.

## Scope and discovered folders

The requested final repositories, prototypes and related stores were inspected. A name-match scan under the accessible parts of `~` also found hub worktrees, download hand-off bundles and nested package/runtime directories. Package-internal directories such as `src/gwas_agentic_ai`, `src/gwas_pipeline`, `benchmarks/agents`, test directories, generated result/log directories and `.egg-info` are reported with their owning project rather than as independent projects. Incidental third-party matches (`~/.hermes/hermes-agent`, `~/Biomni/biomni/agent`, and `~/ClawBio/skills/gwas-*`) are not thesis ancestors; no thesis document claims they supplied final scientific logic. Claude project-state folders under `~/.claude/projects/` and `~/.ssh/agent` are tool/runtime metadata, not research implementations, and were not opened.

The terminal could not enumerate all of `~/Desktop`, but the explicitly requested `~/Desktop/gwas-build-test` path was readable and inspected. The earlier workspace audit records the same macOS permission boundary in `~/gwas-audit/AUDIT.md`.

## Folder-by-folder findings

### Final system repositories

#### `~/gwas-agentic-ai` — integration hub

- **Purpose and period:** versioned contracts, adapters, bounded Supervisor, guardrails, provenance and reporting for the final system. Git history: 2026-09-29 to 2026-10-08; inspected thesis freeze `117be97`.
- **Key modules:** `src/gwas_agentic_ai/supervisor/{router,executor,loop,review}.py` controls the bounded state machine and human review; `orchestration/actions.py` defines the finite action registry; `tools/{build_resolver,harmonisation,postgwas,evidence}/` wraps authority repositories; `provenance/` records machine/pin state; `reporting/` and `supervisor/report*.py` produce deterministic reports; `scripts/benchmark/` runs B1.
- **Approach:** an LLM may propose a next action from an allowlist, while deterministic policy, adapters and scientific tools retain execution authority. Typed H1/H2 contracts and checksummed run artifacts cross repository boundaries.
- **Lineage evidence:** `docs/MIGRATION_PLAN.md` explicitly names the source projects and what was adapted; `CLAUDE.md` identifies the authoritative sibling repositories and superseded prototypes; ADR-001/002/003/004/006/007/008/009 record the bounded-action, deterministic-science, build-authority, schema, evidence, review, benchmark and provenance decisions.
- **Problems that shaped it:** `docs/audit_report.md` records silent build fall-through, label-only trust, p-value-scale inference, premature palindrome handling, absent drop gates, first-N sampling, incomplete environment capture, invented citations, incomplete provenance and missing effect-size sanity checks. `docs/DECISION_LOG.md` records the resulting DL-001, DL-002, DL-003 and DL-005 policies.

#### `~/gwas-build-agent-ready` — authoritative build resolver

- **Purpose and period:** deterministic, reference-backed genome-build resolution. Git history: 2026-09-01 to 2026-10-08; inspected main `1c67da2`.
- **Key modules:** `src/gwas_build_agent/agent/genome_build_agent.py` coordinates resolution; `tools/filename_detector.py` handles only recognised assembly tokens; `tools/coordinate_inference.py` performs seeded reservoir sampling and reference comparison; reference-provider/index modules load and query registered references.
- **Approach:** metadata/header/filename claims plus optional coordinate/reference evidence, with no LLM. Coordinate-only evidence is capped at `MEDIUM`; final hub policy routes anything below `HIGH` to review.
- **Kept/adapted:** the hub imports this package through `src/gwas_agentic_ai/tools/build_resolver/adapter.py`; it preserves native evidence and adds typed contracts and the stricter DL-001 gate (`docs/BUILD_RESOLVER_ADAPTER.md`).
- **Problems/fixes:** commits `7db5375`, `a8fc43a`, `f4092f4` and `81e9224` address HIGH-confidence fall-through, biased first-N sampling/cache provenance, lookup performance, false filename tokens such as numeric substrings, and ID-less reference-row accounting. These correspond to audit C1/C2/M4 and the real build-test findings in `docs/validation/BUILD_TESTSET_REAL.md`.

#### `~/gwas-harmonization-main` — authoritative harmoniser

- **Purpose and period:** deterministic Python/GWASLab harmonisation to canonical GRCh37, QC accounting and derived outputs. Repository Git history: 2026-09-29 to 2026-10-08; inspected main `7526253`.
- **Key modules:** `scripts/run_canonical_grch37.py` is the canonical runner; `src/gwas_pipeline/harmonize.py` applies explicit mappings and effect/sample-size rules; `gwaslab_bridge.py` reconciles GWASLab state; `qc.py` assigns row fates and metrics; `palindromes.py` applies palindrome policy; `run_contract.py` records the execution contract.
- **Approach:** deterministic scientific processing with explicit column mapping, reference resources and row-level PASS/REVIEW/EXCLUDE accountability; no LLM performs allele or statistical transformations.
- **Kept/adapted:** the final hub calls this repository unchanged through `tools/harmonisation/adapter.py` and creates the row-exact H2 PASS derivative. The adapter validates H1/H2 identity and lineage rather than reimplementing harmonisation (`docs/HARMONISATION_ADAPTER.md`).
- **Problems/fixes:** audit M1/M2/M3 and DL-002/003/005 led to corrected transformation propagation, explicit p-value-scale treatment, palindrome quarantine, excluded-row gates and a separate I/D-indel category. Commit `0b92739` added per-variant sample size needed for Howard validation; `a5a6071` made gzip artifacts reproducible. [UNCLEAR: `docs/HISTORY.md` describes work predating the repository's first Git commit, so the exact pre-import history cannot be reconstructed from this repository alone.]

#### `~/gwas-postgwas` — authoritative post-GWAS package

- **Purpose and period:** deterministic LD clumping, locus definition, build-matched annotation/positional gene mapping and transparent prioritisation. Git history: 2026-09-30 to 2026-10-08; inspected main `a357a83`.
- **Key modules:** `src/gwas_postgwas/workflow.py` composes the workflow; `loci/{clumping,lead_variants,locus_definition}.py` handles PLINK results and loci; `annotation/{vep,gene_mapping}.py` handles declared annotation modes; `prioritisation/{evidence,gene_scoring}.py` ranks evidence; `provenance/manifest.py` records runs.
- **Approach:** deterministic Python plus PLINK/VEP or an explicitly declared `positional_only` mode; build, ancestry and references are configuration, never inferred from filenames. Effect/other alleles are not treated as REF/ALT.
- **Kept/adapted:** the hub calls the package via `tools/postgwas/adapter.py`; Project 4's clumping and mapping questions were retained but rewritten with typed inputs, reference registries and mismatch rejection (`docs/PROJECT4_MIGRATION.md`).
- **Problems/fixes:** Project 4 declared GRCh36 while saved VEP material reported GRCh38. The final package keeps that case only as a mismatch regression fixture and explicitly states that rsID correspondence is not liftover. Commit `ba98efc` makes `positional_only` and `VEP_NOT_RUN` explicit. Real local VEP/reference-panel scientific validation remains incomplete (`README.md`, `docs/SCIENTIFIC_LIMITATIONS.md`).

#### `~/literature-evidence-agent-ollama` — literature authority repository

- **Purpose and period:** provenance-aware PubMed/Europe PMC/arXiv/OpenAlex/Crossref retrieval, legal-access resolution, optional LLM synthesis and citation validation. Git history: 2026-09-30 to 2026-10-08; inspected main `68f0cc2`.
- **Key modules:** `src/litagent/sources/` implements retrieval; `access.py`, `dedup.py` and `quality.py` create deterministic evidence records; `grounding.py` enforces PMID grounding; `llm_reasoning.py` provides optional synthesis; `runner.py` and `report/render.py` execute and report.
- **Approach:** deterministic discovery and evidence records; optional bounded synthesis via Ollama/cloud providers; no paywall bypass.
- **Kept/adapted:** the thesis hub deliberately uses the structured deterministic retrieval path through `tools/evidence/adapter.py`, not free-form synthesis (`docs/EVIDENCE_ADAPTER.md`, ADR-006).
- **Problems/fixes:** audit M6 found that identifier validity alone did not stop invented/unreturned citations. Commit `62dab38` added `ground_pmid_citations`, which removes claims citing PMIDs not returned in the current run and marks them unsupported. Entailment/claim faithfulness remains distinct from identifier grounding.

### Hub worktrees and post-freeze branches

These share history with an authority repository and are not separate implementations.

#### `~/gwas-agentic-ai-claude`

- **Purpose/period:** hub worktree for `docs/dl-006-hpc-out-of-scope`; Git 2026-09-29 to 2026-09-30, HEAD `05fe0ab`.
- **Key evidence:** commit `05fe0ab` documents DL-006: thesis execution is local-laptop scope rather than implemented HPC execution.
- **Relationship/outcome:** documentation branch, conceptually clarifying the final scope; not a scientific-code source. [UNCLEAR: this branch is not an ancestor of the inspected freeze `117be97`; whether its wording was incorporated elsewhere is not established by ancestry.]

#### `~/gwas-agentic-ai-codex2`

- **Purpose/period:** hub worktree for `validation/build-testset`; Git 2026-09-29 to 2026-10-07, HEAD `8005600`.
- **Key evidence:** build truth-set configs, `scripts/validation/run_build_real_testset.py`, and `docs/validation/{BUILD_TESTSET_REAL,RQ1_X37_STUDY_Y_ACCURACY}.md`.
- **Relationship/outcome:** real-data validation branch already represented in the later hub history; it exposed filename-token/ID-less-row defects fixed in the build authority repository.

#### `~/gwas-agentic-ai-mss`

- **Purpose/period:** conventional MungeSumstats comparison worktree; unique commits 2026-10-08 (`88825a8`, `d5eb53b`, `f41931a`).
- **Key modules:** `scripts/baselines/run_mungesumstats_howard.R`, diagnostic `run_mungesumstats_howard_c.R`, and `compare_mungesumstats_howard.py`; findings in `docs/validation/MUNGESUMSTATS_COMPARISON.md`.
- **Approach:** R/Bioconductor `MungeSumstats::format_sumstats`, run with explicit parameters, compared without changing either tool.
- **Relationship/outcome:** external conventional baseline, not an ancestor. It was retained as comparative evidence and exposed an allele-semantics issue: under MSS's documented A2-effect convention, its inferred-direction output did not numerically align with the harmoniser; disabling inference was a diagnostic, not a fix.
- **Problem/design effect:** the comparison reinforces the need to record effect-allele convention and every parameter rather than treating matching column names as matching semantics.

#### `~/gwas-agentic-ai-postfreeze`

- **Purpose/period:** worktree `validation/postfreeze-data` at the freeze commit `117be97` (shared history 2026-09-29 to 2026-10-08).
- **Key material:** uncommitted case configs and validation manifests named for post-freeze build datasets; no unique commit.
- **Relationship/outcome:** not part of the validated frozen lineage. No data rows were opened. [UNCLEAR: the provenance and intended disposition of the uncommitted post-freeze cases cannot be established from committed history.]

#### `~/gwas-agentic-ai-thesis`

- **Purpose/period:** thesis-writing worktree on `thesis/draft`; shared Git begins 2026-09-29, thesis-specific commits are 2026-10-08 (`a2ef080`, `0847162`, `fcbe279`).
- **Key material:** `thesis/` outline, references and generated Word build; this lineage note is Methods support.
- **Relationship/outcome:** documentation consumer of the final frozen system, not a source of scientific algorithms.

#### `~/gwas-harmonization-indel`

- **Purpose/period:** post-freeze harmoniser worktree `fix/indel-review-not-abort`; shared Git begins 2026-09-29, unique commit `dae37a5` on 2026-10-09.
- **Key modules:** changes to `gwaslab_bridge.py` and `run_canonical_grch37.py`, tests in `tests/test_indel_unsupported.py`, decision record in `docs/DECISION_LOG.md`.
- **Approach/outcome:** proposed DL-007 routes sequence indels and unsupported allele changes to REVIEW instead of aborting the whole run. It is explicitly post-freeze and is not claimed as part of `v1.0-thesis`.
- **Problem:** a GWASLab-trimmed sequence indel produced an unsupported transformation and aborted two runs; the chromosome-1 validation extracts contained no sequence indels, so the gap was not covered by the frozen validation.

### Earlier orchestration and agent prototypes

#### `~/GWASAgent`

- **Purpose and period:** evolving GWAS study-selection, summary-statistics, gene/literature and evidence-validation research code. Git history: 2026-08-05 to 2026-09-30; HEAD `df3140c` on `refactor/modular-langgraph-workflow`.
- **Key modules:** `src/gwas_agent/agents/gwas_study_agent.py` is a bounded LangGraph study agent; `scripts/01_minimal_langgraph.py` through `07_complete_langgraph_workflow.py` develop artifact-validation nodes; `Snakefile.sumstats` is a deterministic workflow; `scripts/{interpret_with_llm,validate_claim_provenance,validate_claim_support,benchmark_llm_models}.py` implement interpretation, evidence checks and model benchmarking.
- **Approach:** deterministic Snakemake analysis plus local Ollama interpretation, ChromaDB retrieval, LangGraph orchestration and explicit provenance/semantic-support validation.
- **Kept/adapted:** ADR-006 and `docs/MIGRATION_PLAN.md` explicitly retain evidence/provenance concepts, bounded study-agent concepts and benchmark ideas. The final hub reimplements typed contracts, adapters and a simpler Supervisor rather than importing this LangGraph workflow.
- **Rejected/problems:** `CLAUDE.md` marks it a concept source, not a scientific authority. `docs/REPOSITORY_AUDIT.md` records duplicate scripts, hard-coded external paths, protected artifacts and incomplete provenance. Its canonical LangGraph entry point validates supplied artifacts; success is not evidence that it generated or scientifically validated them (`docs/ENTRY_POINTS.md`).

#### `~/GWASAgent/gwas-coscientist-integrated`

- **Purpose and period:** governed integration prototype linking build, harmonisation, post-GWAS and evidence adapters. Separate Git repository with two commits on 2026-09-17; HEAD `33a94f2`.
- **Key modules:** `src/gwas_coscientist/orchestration/{actions,router,graph,state}.py`, `tools/existing/` adapters, approval records, provenance manifests and reporting; `demo.py` runs synthetic fixtures.
- **Approach:** LangGraph action/state graph with a dynamic action registry, adapter calls, approval records and a synthetic demo.
- **Kept/adapted:** the finite action vocabulary, typed state, adapter boundaries, approval records and provenance/report concepts informed the hub (migration-plan steps 3, 6 and 7).
- **Rejected/problems:** its action enum included `APPROVE_STUDY`, `APPROVE_BUILD_REVIEW` and `APPROVE_QC_WARNINGS`; its default router selected an available action and accepted `HIGH` or `MEDIUM` build confidence. `docs/MIGRATION_PLAN.md` explicitly rejects legacy self-approval actions and model defaults. The final router can request review but only a separate human `resume()` can approve; it also does not import LangGraph. Validation here was synthetic only.

#### `~/GWASAgent/multimodel`

- **Purpose/period:** local multi-model overlay within the GWASAgent history; present by the 2026-09-30 snapshot. [UNCLEAR: its own creation date is not independently recorded because it is not a separate repository.]
- **Key modules:** `src/gwas_multimodel/supervisor.py` runs bounded roles; configuration assigns Ollama models; bridge/guardrail code validates evidence IDs and optionally launches a fixed Snakemake target.
- **Approach:** role-specialised literature, hypothesis, critique and ranking models in a bounded order, with evidence-ID validation and manual approval.
- **Kept/adapted:** fixed action order, evidence-ID constraints, explicit model records and multi-model benchmarking informed the final Supervisor/B1 concepts.
- **Rejected/problems:** the final system does not delegate scientific interpretation to a role ensemble or inherit model defaults; deterministic tools remain authoritative. `CLAUDE.md` marks this overlay superseded.

#### `~/GWASAgent/crewai_multimodel`

- **Purpose/period:** CrewAI four-role co-scientist inside a LangGraph approval/revision loop; present by the 2026-09-30 snapshot. [UNCLEAR: its own creation date is not independently recorded.]
- **Key modules:** `src/gwas_co_scientist/graph.py`, `crew/crew.py`, `validator.py`, `cli.py`, `ui.py` and `report.py`.
- **Approach:** CrewAI agents, LangGraph state/interrupts, ChromaDB RAG and local Ollama models.
- **Kept/adapted:** explicit human interruption, evidence-grounded role outputs and validation/revision concepts were useful experiments.
- **Rejected/problems:** `cli.py` provides `--yes` automatic approval; role/model defaults and a broad autonomous reasoning layer were inappropriate for the final scientific control boundary. The hub uses a small action proposer, deterministic guardrails and no CrewAI/LangGraph dependency. `CLAUDE.md` marks it superseded.

#### `~/gwas-orchestrator`

- **Purpose and period:** deterministic, no-LLM LangGraph orchestration of build resolution and harmonisation. One Git commit, `02cc9c7`, on 2026-09-16.
- **Key modules:** `src/gwas_orchestrator/` graph/state/adapters and profile configuration; run artifacts include a build-agent metadata check.
- **Approach:** paths/status/counts/provenance in graph state; only GRCh37 with HIGH confidence proceeds automatically, all other build outcomes require review.
- **Kept/adapted:** strict build routing, artifact-oriented state and external tool adapters influenced the hub (`docs/MIGRATION_PLAN.md`).
- **Superseded:** the final Supervisor uses its own typed state machine and guardrails rather than LangGraph, and extends beyond build/harmonisation to post-GWAS, evidence and full provenance. Two untracked configs noted by `~/gwas-audit/AUDIT.md` mean the one commit may not describe every local experiment.

#### `~/gwas_harmonizer_agent`

- **Purpose and period:** early non-Git harmonisation-agent scaffold; files dated 2026-08-24.
- **Key modules:** `src/gwas_harmonizer_agent/{agent,harmonizer,inspector,reference,validator}.py`, `run_example.sh`, and tests.
- **Approach:** deterministic normalization/QC with optional Ollama explanations.
- **Kept/adapted:** the high-level rule that models orchestrate or explain while deterministic code changes variants survives in the final architecture.
- **Rejected/problems:** its README states that effect-direction transforms, indel normalization, frequency-aware palindromes and benchmarking were absent. `gwas-agentic-ai/CLAUDE.md` explicitly marks it superseded; none of its scientific logic is an authority in the final system.

#### `~/project-3-gwas-ai-agent`

- **Purpose and period:** non-Git GWAS-to-biology prototype, approximate file dates 2026-06-23 to 2026-09-10.
- **Key modules:** `Snakefile` and `scripts/01`–`06` implement association parsing, SNP-to-gene mapping, PubMed retrieval, ChromaDB construction, Ollama interpretation and report generation; `run_all.sh` is the shell entry point.
- **Approach:** fixed Snakemake/shell pipeline with direct LLM narrative generation.
- **Kept/adapted:** the broad association-to-gene-to-literature sequence informed later evidence workflows; the final system replaces it with typed post-GWAS and evidence adapters plus explicit provenance.
- **Rejected/problems:** fixed paths, duplicated scripts/artifacts, direct narrative generation and incomplete provenance. Final documentation marks the similarly named `project-3-gwas-ai-agent` superseded. [UNCLEAR: other documents call `~/project-gwas-ai-agent`; whether that was an earlier name/copy of this exact directory is not established.]

#### `~/project4_real_data`

- **Purpose and period:** non-Git HapMap/PLINK real-data exercise extended through clumping, VEP/nearby-gene mapping and model benchmarking; approximate file dates 2026-07-10 to 2026-09-29. Its top-level README is empty.
- **Key modules:** `Snakefile.hapmap`, numbered `scripts/01`–`10`, `annotate_lead_snps_vep.py`, `map_nearby_genes.py`, `benchmark_models.py`, and shared Snakemake rules.
- **Approach:** deterministic PLINK QC/association followed by scripted annotation and LLM comparison.
- **Kept/adapted:** historical clump and annotation behavior became small regression fixtures and motivated the final post-GWAS package (`gwas-postgwas/docs/PROJECT4_MIGRATION.md`).
- **Rejected/problems:** configuration declared GRCh36/hg18 while retained VEP responses reported GRCh38; hard-coded paths and loosely coupled scripts made provenance fragile. The final package enforces explicit build/reference identity and labels positional evidence as exploratory, not causal.

#### `~/project-gwas_practice`

- **Purpose and period:** PLINK/HapMap GWAS tutorial practice with QC, population structure, association and PRS exercises. Non-Git project wrapper; file dates span 2015-06-25 to 2026-09-29 because it contains an upstream tutorial repository and copied assets.
- **Key material:** `GWA_tutorial/`, `audit/compute_audit.R`, `scripts/regenerate_gwas_plots.R`, and `prs_analysis/PRSice.R`.
- **Approach:** manual/tutorial PLINK and R workflow rather than an agent.
- **Influence/problems:** local audit notes record placeholders and hard-coded paths, missing files, overwritten outputs, unreliable suffixes, mixed logs/outputs, incomplete relatedness filtering and absent environment capture. The final design instead uses immutable run IDs, explicit registered paths, artifact hashes and environment locks. [UNCLEAR: the exact chronological start and degree of direct code reuse cannot be inferred from copied upstream file dates; no final import from this folder was found.]

### Related baselines, references, data and run stores

These are supporting assets, not code ancestors. Structure only was inspected.

#### `~/gwas-audit`

- **Purpose/period:** one-file read-only workspace inventory, `AUDIT.md`, dated 2026-10-08.
- **Approach/relationship:** metadata and repository audit that identifies authority repos, worktrees, archives, uncommitted material, reference registration and scope gaps. It supports this lineage audit but did not supply scientific code.

#### `~/gwas-build-agent-data`

- **Purpose/period:** build-resolver input/result store with `input/howard` and named result directories; file dates 2026-09-01 to 2026-09-17.
- **Approach/relationship:** validation artifacts for the build agent. No executable module was found at the inspected depth and no data values were opened. [UNCLEAR: exact run-to-commit provenance is not recorded in this directory's visible structure.]

#### `~/Desktop/gwas-build-test`

- **Purpose/period:** registered build-reference indexes, blind-test inputs and a validation result; file dates 2026-08-11 to 2026-10-07.
- **Key structure:** `refs/grch{37,38}_1kg_dbsnp151*`, `data/`, and `results/grch37_validation.json`.
- **Approach/relationship:** external coordinate-reference assets used by the build resolver and real-data test set. It helped expose performance, filename-token and ID-less-row issues; it contains assets, not final orchestration code.

#### `~/gwas-harmonization-references`

- **Purpose/period:** GRCh37/GRCh38 FASTA, allele-frequency, dbSNP and chain-file hierarchy; file dates 2026-04-27 to 2026-09-15.
- **Approach/relationship:** registered external scientific references used by the harmoniser. No implementation code. The prior audit reports GRCh38 dbSNP stubs and a manifest/path mismatch; GRCh37 is the validated target (`~/gwas-audit/AUDIT.md`).

#### `~/gwas-harmonization-results`

- **Purpose/period:** harmonisation result collections, including `readiness_test` and `small-validation`; file dates 2026-08-26 to 2026-09-10.
- **Structure/relationship:** harmonised/filtered outputs, review categories, QC metrics, plots, metadata and reports. These are historical execution evidence, not source code. [UNCLEAR: exact producing commits are not encoded by the directory structure alone.]

#### `~/gwas-harmonization-runs`

- **Purpose/period:** a `small-validation` run store with wrapper log, status, run manifest and checksummed-style outputs; files dated 2026-09-02.
- **Relationship:** later run-record form of the small validation. `~/gwas-audit/AUDIT.md` calls the results/runs collections near-duplicates. [UNCLEAR: byte-level derivation between the two folders was not tested in this read-only, no-pipeline audit.]

#### `~/gwas-postgwas-references`

- **Purpose/period:** GRCh37 LD panel and gene-reference hierarchy; underlying asset dates span 2016-09-23 to 2026-10-08.
- **Structure/relationship:** `grch37/ld/` contains PLINK reference files and `grch37/genes/` contains the gene table/source GTF. These are registered inputs to the post-GWAS package, not code.

#### `~/gwas-validation-data`

- **Purpose/period:** contains the Howard 2019 test input; file dated 2026-09-02.
- **Relationship:** read-only validation input referenced by environment variable and recorded checksum in validation documents. No rows were opened in this audit.

### Download hand-offs and duplicate packages found by the name scan

These non-Git folders have file dates rather than reliable creation histories. They are evidence of intermediate packaging, but a download/copy is not treated as the authoritative lineage unless a final migration document says so.

#### `~/Downloads/gwas-agent` and `~/Downloads/slice1_fresh/gwas-agent`

- **Purpose/period:** two near-identical deterministic “Slice 1” contract/alignment cores; files dated 2026-09-29 to 2026-10-01.
- **Key modules:** `src/gwas_agent/contracts/`, `src/gwas_agent/core/harmonise/{align,pipeline}.py`, frozen JSON schemas and property/architecture tests.
- **Approach:** LLM-free scalar allele-alignment specification with exhaustive row fate accounting.
- **Relationship:** their strict/frozen-contract ideas resemble the final canonical-contract boundary. [UNCLEAR: no import or explicit migration statement proves that either download was copied into the hub or authority harmoniser; direct code ancestry was not established.]

#### `~/Downloads/gwas-harmonization-agent-integrated`

- **Purpose/period:** packaged integrated build/harmonisation agent, files dated 2026-09-01.
- **Key modules:** build resolver, internal harmoniser, BioSand adapter, agent tests and architecture/user guides.
- **Approach:** agent chooses what runs; deterministic internal or BioSand engine performs transformations.
- **Outcome:** conceptually consistent with the final deterministic boundary, but its own README disclaims production-grade effect-direction, palindrome and indel handling. [UNCLEAR: no explicit final migration record identifies this download as a direct code source.]

#### `~/Downloads/gwas-harmonization-main`

- **Purpose/period:** downloaded/working copy of the harmoniser with Nextflow/PBS experiments; files dated 2026-08-21 to 2026-10-07.
- **Key modules:** canonical runner, readiness/preflight/report scripts, `main.nf`, `modules/harmonize_grch37.nf`, and PBS submission wrapper.
- **Approach:** deterministic harmonisation plus experimental workflow/HPC wrappers.
- **Outcome/problems:** `~/gwas-audit/AUDIT.md` records one unrelated Git commit plus twelve unique uncommitted changes. The authoritative repository is `~/gwas-harmonization-main`; the hub's Phase 1 documents say PBS/Nextflow execution was not implemented in the final thesis scope. [UNCLEAR: the disposition of the uncommitted download-only work.]

#### `~/Downloads/gwas-harmonizer-ready`

- **Purpose/period:** hand-off overlay for readiness checks, manifests and PBS/local wrappers around the collaborator runner; files dated 2026-09-02 to 2026-10-07.
- **Key material:** `install_into_repo.sh`, readiness/profile documentation and an overlay tree.
- **Approach/outcome:** it explicitly does not change scientific allele/QC logic. Readiness and manifest concepts appear in the authority harmoniser, but [UNCLEAR: exact file-level ancestry is not recorded].

#### `~/Downloads/GWASAgent_multimodel_bundle`

- **Purpose/period:** packaged precursor/copy of the GWASAgent multimodel overlay; files dated 2026-08-19 to 2026-10-07.
- **Key modules:** `scripts/run_multimodel.py`, `run_approved_analysis.py`, model/runtime configs, prompts and guardrail/supervisor tests.
- **Approach/outcome:** bounded role-specific Ollama agents, evidence-ID validation and a fixed approved Snakemake target. It was superseded by the final single bounded Supervisor; final science remains deterministic. [UNCLEAR: whether the download predates or is a later bundle of `~/GWASAgent/multimodel`.]

#### `~/Downloads/GWAS Harmonization project`

- **Purpose/period:** checksum sidecars for a separately shared harmonisation-reference archive; files dated 2026-08-20.
- **Relationship:** reference-transfer provenance only; no code. The archive relationship is documented in `~/gwas-audit/AUDIT.md`.

#### `~/Downloads/gwas_github_docs_package`

- **Purpose/period:** publication-documentation package dated 2026-10-08.
- **Key material:** `README.md`, `docs/GETTING_STARTED.md`, `docs/PUBLISHING_CHECKLIST.md`.
- **Relationship:** post-freeze documentation draft, not development lineage or scientific code. [UNCLEAR: its authoring source and whether it was intended for the final hub are not recorded in Git.]

## A. Lineage timeline

| Period | Folder | Approach | Outcome |
|---|---|---|---|
| Tutorial assets 2015–2020; local work date unclear | `project-gwas_practice` | Manual PLINK/R HapMap tutorial | **Superseded**; operational failures motivated explicit environments, paths and immutable artifacts |
| Jun–Sep 2026 (file dates) | `project-3-gwas-ai-agent` | Snakemake GWAS-to-gene-to-PubMed/Chroma/Ollama pipeline | **Adapted conceptually**; direct narrative and weak provenance superseded |
| Jul–Sep 2026 (file dates) | `project4_real_data` | PLINK QC/GWAS, clumping, VEP/positional mapping, model benchmark | **Adapted as regression source**; build-mismatched annotation rejected |
| Aug 2026 (file dates) | `gwas_harmonizer_agent` | Deterministic mini-harmoniser plus optional LLM explanation | **Superseded**; deterministic boundary kept, scientific engine rejected |
| Aug–Sep 2026 | `GWASAgent` | Snakemake, retrieval/RAG, local LLM, LangGraph validation and provenance | **Adapted conceptually** for evidence, provenance, study control and benchmarks |
| 1 Sep–8 Oct 2026 | `gwas-build-agent-ready` | Deterministic reference-backed build resolver | **Kept** as external scientific authority; stricter hub gate added |
| 16 Sep 2026 | `gwas-orchestrator` | No-LLM LangGraph build→harmonisation coordinator | **Adapted conceptually**, then superseded by typed custom Supervisor |
| 17 Sep 2026 | `GWASAgent/gwas-coscientist-integrated` | Dynamic LangGraph actions, adapters, approvals and provenance | **Adapted** action/state/provenance ideas; self-approval and MEDIUM routing rejected |
| By 30 Sep 2026 | `GWASAgent/multimodel`, `crewai_multimodel` | Role-specific local-model supervisors; CrewAI/LangGraph/RAG variant | **Experimental/superseded**; evidence constraints and human pause kept |
| 29 Sep–8 Oct 2026 | `gwas-harmonization-main` | Deterministic GWASLab/reference harmonisation and QC | **Kept** as external scientific authority |
| 30 Sep–8 Oct 2026 | `gwas-postgwas` | Deterministic PLINK/locus/annotation/ranking package | **Kept**, rewritten from Project 4 lessons |
| 30 Sep–8 Oct 2026 | `literature-evidence-agent-ollama` | Deterministic retrieval plus optional grounded synthesis | **Selected adaptation**: retrieval kept; free-form synthesis excluded from final hub path |
| 29 Sep–8 Oct 2026 | `gwas-agentic-ai` | Typed adapters, bounded action proposer, deterministic policy/gates, provenance | **Final integrated system** |
| 7–8 Oct 2026 | `gwas-agentic-ai-codex2`, `gwas-agentic-ai-mss` | Real build validation and conventional MSS baseline | **Validation evidence**, not runtime ancestors |
| 9 Oct 2026 | `gwas-harmonization-indel` | Post-freeze DL-007 failure fix | **Proposed after freeze**; not part of validated v1.0 thesis system |

## B. Final-component lineage map

| Final component | Influenced by (folder + path) | What changed and why |
|---|---|---|
| **Build resolver** | `gwas-build-agent-ready/src/gwas_build_agent/agent/genome_build_agent.py` and `tools/coordinate_inference.py`; strict routing prototype in `gwas-orchestrator/src/gwas_orchestrator/`; integrated prototype `GWASAgent/gwas-coscientist-integrated/src/gwas_coscientist/orchestration/router.py` | The authority resolver was retained behind `gwas-agentic-ai/src/gwas_agentic_ai/tools/build_resolver/adapter.py`. The hub added typed contracts and DL-001: only reference-supported `HIGH` proceeds; label-only, inconclusive and `MEDIUM` outcomes require review. Seeded all-file sampling, indexed lookup and known filename tokens replaced biased first-N sampling and false token matches. |
| **Harmoniser** | Authority `gwas-harmonization-main/scripts/run_canonical_grch37.py` and `src/gwas_pipeline/{harmonize,gwaslab_bridge,palindromes}.py`; early boundary idea in `gwas_harmonizer_agent/src/gwas_harmonizer_agent/harmonizer.py`; scalar-spec experiment in `Downloads/gwas-agent/src/gwas_agent/core/harmonise/align.py` (direct ancestry unproven) | The final hub wraps the authority runner rather than importing prototype allele logic. Explicit mapping/p-value scale, corrected effect-direction propagation, row-level fate accounting, per-variant N and GRCh37 reference validation replaced incomplete prototype behavior. Palindromic and I/D-coded rows are quarantined rather than silently made analysis-ready; the separate sequence-indel abort was discovered only post-freeze (DL-007). |
| **QC gates / H1→H2** | `gwas-harmonization-main/src/gwas_pipeline/qc.py`; exhaustive-fate concept in `Downloads/gwas-agent/src/gwas_agent/core/harmonise/pipeline.py`; audit findings in `gwas-agentic-ai/docs/audit_report.md` | H1 preserves accountable PASS/REVIEW/EXCLUDE outcomes; H2 is a byte-verifiable PASS-only derivative. DL-003 adds a 5% excluded-row review gate while reporting palindromes separately; DL-005 distinguishes excluded SNV reference mismatches from I/D indels. Final Supervisor re-checks these deterministic verdicts and cannot waive non-waivable failures. |
| **Post-GWAS** | `project4_real_data/Snakefile.hapmap`, `scripts/annotate_lead_snps_vep.py`, `scripts/map_nearby_genes.py`; rewritten authority modules in `gwas-postgwas/src/gwas_postgwas/` | Project 4's clumping and positional questions were retained, not its scripts. The package adds canonical schema checks, explicit build/ancestry/reference identities, PLINK provenance, typed loci/evidence and deterministic ranking. The GRCh36/GRCh38 VEP mismatch became a rejection regression; positional-only mode explicitly records `VEP_NOT_RUN` and does not imply causal genes. |
| **Literature evidence** | `project-3-gwas-ai-agent/scripts/03*`–`06*`; `GWASAgent/scripts/{query_literature_vector_db,validate_claim_provenance,validate_claim_support}.py`; `literature-evidence-agent-ollama/src/litagent/{sources,grounding}.py` | The final path keeps deterministic source retrieval, stable evidence records and legal-access state, and does not use optional LLM synthesis in the hub. The pinned literature package contains and tests blocking of model-written claims that cite unreturned PMIDs (`62dab38`, `src/litagent/grounding.py`, `tests/test_pmid_grounding.py`), and the hub contract rejects claim links to IDs absent from the retrieved corpus (`tests/contract/test_evidence_request.py::test_invented_citation_is_rejected`). [UNCLEAR: the recorded final hub run performed retrieval only, recorded `llm_processing_location=NOT_USED`, and produced no model-written claims, so it did not exercise or prove unreturned-PMID blocking at runtime.] Claim entailment remains a separate, incompletely validated question. |
| **Supervisor** | `gwas-orchestrator/src/gwas_orchestrator/`; `GWASAgent/src/gwas_agent/agents/gwas_study_agent.py`; `GWASAgent/gwas-coscientist-integrated/src/gwas_coscientist/orchestration/`; multimodel/CrewAI graphs under `GWASAgent/` | The final `gwas-agentic-ai/src/gwas_agentic_ai/supervisor/` is a small custom state machine, not LangGraph/CrewAI. The model sees allowlisted state and proposes only registered actions; it cannot provide paths, parameters, thresholds or approvals. Approval actions were removed from the model action space, and only typed human review/resume can continue a paused run. |
| **Provenance and report** | `GWASAgent/scripts/validate_claim_provenance.py`; integrated prototype provenance/report modules; `gwas-orchestrator` artifact state; readiness manifests from the harmoniser hand-offs | Conceptual provenance was expanded into immutable run IDs, SHA256 artifacts, parent/child H1–H2 lineage, tool Git pins/dirty state, reference/config hashes, model prompt/parameters/raw response, guardrail verdicts, interventions and deterministic HTML/JSON reports. ADR-009 requires enough capture to reconstruct a run because older prototypes could not be reconstructed from Git/artifacts alone. |
| **B1 Supervisor benchmark** | `GWASAgent/scripts/benchmark_llm_models.py`; multimodel role comparisons; benchmark contract ideas in `GWASAgent/gwas-coscientist-integrated/src/gwas_coscientist/benchmarking/` | The final `gwas-agentic-ai/scripts/benchmark/` isolates Supervisor decision quality from scientific-tool validity. A frozen truth set, baseline provider, identical allowed context, guardrail outcomes, latency and failure classes replace open-ended biological-quality comparison. B1 is fixture/action-decision evidence; it is not proof of real-data scientific correctness. |

## C. Design decisions traced to earlier failures

1. **A claimed genome-build label is not sufficient evidence.** Earlier resolver behavior could return `HIGH` from a sidecar label and allow requested coordinate validation to fall through. Evidence: `gwas-agentic-ai/docs/audit_report.md` C1/C2; `docs/DECISION_LOG.md` DL-001; fixes in `gwas-build-agent-ready` commits `7db5375` and `81e9224`.
2. **The model may request review but may not approve its own work.** The integrated prototype exposed approval actions and the CrewAI CLI exposed `--yes`. Evidence: `GWASAgent/gwas-coscientist-integrated/src/gwas_coscientist/orchestration/actions.py`; `GWASAgent/crewai_multimodel/src/gwas_co_scientist/cli.py`; rejection in `gwas-agentic-ai/docs/MIGRATION_PLAN.md`; final boundary in `PHASE3_SUPERVISOR_REPORT.md`.
3. **Scientific parameters must be explicit and recorded.** Earlier p-value handling inferred scale from a column name, and older model overlays carried defaults. Evidence: `gwas-agentic-ai/docs/audit_report.md` C3; `docs/DECISION_LOG.md` DL-002; final `ProviderConfigV1` behavior in `PHASE3_SUPERVISOR_REPORT.md`.
4. **Every input row needs an accountable fate and aggregate gates.** Earlier code lacked a dropped-row threshold and transformed palindromes before review. Evidence: audit M1–M3; DL-003 in `docs/DECISION_LOG.md`; H1/H2 validation in `docs/HARMONISATION_ADAPTER.md`.
5. **Indels must not be conflated with SNV reference mismatch.** The first DL-005 gate blocked Howard because already excluded I/D-coded indels were counted as mismatches; later sequence indels could abort a run. Evidence: `gwas-agentic-ai/docs/DECISION_LOG.md` DL-005; `gwas-harmonization-indel/docs/DECISION_LOG.md` DL-007. DL-007 is post-freeze and not included in the validated release.
6. **Build matching is mandatory across post-GWAS annotation.** Project 4 combined a declared GRCh36 input with retained GRCh38 VEP responses. Evidence: `gwas-postgwas/docs/PROJECT4_MIGRATION.md`; mismatch tests and limitations in that repository.
7. **A real citation identifier is not sufficient grounding.** The literature tool previously detected invented citations without blocking the claims. Evidence: audit M6; `literature-evidence-agent-ollama/src/litagent/grounding.py`; commit `62dab38`.
8. **Provenance must capture executable context, not merely final files.** Older projects contained hard-coded paths, duplicated scripts, unrecorded environment/model settings and histories that cannot be reconstructed. Evidence: `GWASAgent/docs/REPOSITORY_AUDIT.md`; `project-gwas_practice/docs/10_errors_and_lessons.md`; `gwas-agentic-ai/docs/adr/ADR-009-provenance-requirements.md`; final `docs/PROVENANCE.md`.
9. **Scientific, agent and model validation must be separated.** Earlier multimodel benchmarks mixed reasoning quality with pipeline outcomes. Evidence: ADR-008 and `gwas-agentic-ai/docs/BENCHMARKING.md`; fixture limitation in `docs/validation/BENCHMARK_B1.md`.

## D. Unclear items

- [UNCLEAR: `gwas-harmonization-main/docs/HISTORY.md` describes work before the repository's first Git commit; exact pre-import authorship and chronology are not reconstructable from that Git history.]
- [UNCLEAR: whether the text of the unmerged `gwas-agentic-ai-claude` DL-006 branch was incorporated elsewhere in the final freeze.]
- [UNCLEAR: provenance and intended disposition of uncommitted cases in `gwas-agentic-ai-postfreeze`; they are not part of committed validated history.]
- [UNCLEAR: exact producing commits for `gwas-build-agent-data`, `gwas-harmonization-results` and `gwas-harmonization-runs`, and whether the two harmonisation output trees are byte-derived from one another.]
- [UNCLEAR: whether references to `~/project-gwas-ai-agent` denote an earlier name/copy of `~/project-3-gwas-ai-agent`.]
- [UNCLEAR: precise creation dates for `GWASAgent/multimodel` and `GWASAgent/crewai_multimodel`, which have no independent Git history.]
- [UNCLEAR: the local chronological start and amount of direct reuse from `project-gwas_practice`; copied upstream dates are not reliable local development dates.]
- [UNCLEAR: direct code ancestry from either downloaded `gwas-agent` Slice 1 copy to the final hub/harmoniser; conceptual similarity is not proof.]
- [UNCLEAR: disposition of unique uncommitted Nextflow/PBS work in `~/Downloads/gwas-harmonization-main`.]
- [UNCLEAR: exact file-level ancestry of `~/Downloads/gwas-harmonizer-ready` into the authority harmoniser.]
- [UNCLEAR: whether `~/Downloads/GWASAgent_multimodel_bundle` predates or is a later package of `~/GWASAgent/multimodel`.]
- [UNCLEAR: authoring source and intended destination of `~/Downloads/gwas_github_docs_package`.]
- [UNCLEAR: folders elsewhere under macOS-protected Desktop/Documents could not be enumerated; the explicitly requested Desktop path was inspected.]
- [UNCLEAR: unreturned-PMID blocking was implemented and tested in the pinned literature package and hub contracts, but the recorded final hub run used retrieval only and therefore did not exercise that blocking path.]
