# Phase 1 Report

Date: 2026-09-29

Scope: architectural foundation only

Authority reviewed: `<HOME>/INTEGRATION_AUDIT.md` (read completely before creation)

## 1. Files created

- Repository controls: `.gitignore`, `pyproject.toml`, `README.md`, this report.
- Python foundation: package initializers; shared enums/primitives; build, sumstats, harmonisation, post-GWAS, evidence, agent, execution, provenance, and benchmark contracts; bounded action registry; build guardrail; agent/execution/model protocols.
- Documentation: architecture, action space, canonical schema, contract catalogue, guardrails, execution architecture, benchmarking, provenance, migration plan, Phase-2 scientific test specification, and ADR-001 through ADR-009.
- Test specifications/implementation: Phase-1 contract and architecture tests plus explicit scientific/integration/regression placeholders that make no pass claim.
- Empty-domain documentation: configs, workflows, PBS, examples, and all benchmark suite/fixture/truth-set directories.

The exact current file inventory must be generated from Git immediately before review because this report is itself part of that inventory.

## 2. Architecture decisions

The control plane is bounded and tool-grounded; scientific calculations are deterministic. Large scientific data stays in immutable artifacts rather than agent state. The build resolver is a mandatory upstream authority. Human review is a typed blocking state. Mac hosts control/evidence/reporting; HPC hosts allowlisted deterministic Nextflow/PBS compute. Job contracts contain workflow IDs, not commands. Reports link stage-native artifacts.

## 3. Contracts created

`BuildResolutionV1`, `CanonicalSumstatsV1`/row v1, `HarmonisationManifestV1`, `PostGWASResultV1`, `EvidenceBundleV1`, `AgentActionV1`, `AgentObservationV1`, `HumanReviewRequestV1`, `RunManifestV1`, `BenchmarkResultV1`, `JobSpecV1`, `JobStatusV1`, and `ResultManifestV1`, plus nested typed identities/records. Exact semantics and optionality are in `docs/CONTRACTS.md` and `docs/CANONICAL_SCHEMA.md`.

## 4. Guardrails defined

Unknown/ambiguous/conflicting builds cannot proceed; current GRCh36 cannot proceed; reference mismatch, invalid schema, absent required ancestry/panel, or unverified correction propagation blocks processing. The action space is finite, command-like payload fields are rejected recursively, retries/steps are finite, and repeated failure escalates. Citation identity is separated from claim support; unsupported claims are explicit.

## 5. Benchmark design

Scientific, agent, model, and compute suites are independent and emit `BenchmarkResultV1`. Harness controls include data/truth set, prompt, model/parameters, tools, config, timeout, retries, allowed actions, machine/backend, and seed. Raw JSON records support later derived Parquet/statistical analysis. No expensive benchmark or scientific validation was executed.

## 6. Mac/HPC design

Mac owns the supervisor, models, literature, registry, harness, and reports. HPC owns deterministic harmonisation/PLINK/VEP/large-file processing. `JobSpecV1` is validated against a developer-maintained workflow and parameter schema; PBS/Nextflow adapters return lifecycle and result manifests. No PBS or Nextflow implementation was created or run.

## 7. Migration map

The gated order is contracts -> build adapter -> harmoniser correction -> harmoniser/post-GWAS adapter -> post-GWAS -> evidence consolidation -> supervisor -> HPC -> benchmarks -> reporting/release. Each source, destination, adapter, contract, dependencies, acceptance test, and rollback is documented in `docs/MIGRATION_PLAN.md`. No source implementation was copied or migrated.

## 8. Scientific risks carried forward

- Critical: corrected allele orientation/effect statistics are not proven to reach the harmoniser's exact written dataframe.
- Critical: the harmoniser's canonical runner assumes GRCh37 and can bypass the safe gate.
- High: canonical rsID backfill and harmoniser/post-GWAS schema semantics are incompatible.
- High: audited GRCh38 reference assets are incomplete/mismatched and not a validated bundle.
- High: historical GRCh36 VEP results and distance-only “independent loci” language are unsafe.
- Medium: build thresholds/first-N sampling/position coercion require validation; post-GWAS ranking is heuristic; citation ID validity is not entailment.
- Advanced methods listed as absent by the audit remain absent and out of scope.

## 9. Open questions

1. Approve the canonical meaning/format precedence of `variant_id`, `rsid`, and the existing harmoniser's `snp_id`/`dbsnp_rsid_grch37`.
2. Decide whether Phase 2 rejects p-value zero or preserves it with an explicit underflow representation/policy.
3. Decide whether both beta and OR may coexist after source validation; the existing integrated prototype requires exactly one.
4. Approve resolver confidence thresholds and a stratified/randomized sampling protocol.
5. Approve palindromic-variant frequency/ancestry policy and multiallelic decomposition policy; none was invented here.
6. Establish a checksummed reference registry with assembly accession, contig convention, completeness checks, and approved ancestry-panel vocabulary.
7. Define who may approve each human gate and whether any gate is non-overridable (reference mismatch is recommended non-overridable).
8. Approve maximum agent steps/retries after agent benchmark evidence; suggested documentation defaults are not scientific thresholds.
9. Choose environment isolation (locked per-tool environments versus containers) across Python 3.10/3.11 constraints.
10. Define cloud-provider consent, data classification, retention, and cost policy.

## 10. Exact recommended Phase-2 task

Implement only a read-only `GenomeBuildResolver` adapter from `<REPO_ROOT>/build-resolver` to `BuildResolutionV1`, without changing resolver logic. Create provenance-preserving known-answer fixtures for reviewed GRCh37, GRCh38, UNKNOWN, AMBIGUOUS, and conflicting-evidence cases; test that only approved resolved builds can create the next typed request. In the same task, benchmark current thresholds and first-N sampling against a predeclared truth set, but do not begin harmoniser integration until the adapter results and policy are reviewed.

## Verification status

Phase-1 contract/architecture tests were executed with the existing `GWASAgent/gwas-coscientist-integrated` Python 3.11 environment; no dependency was installed. Scientific, external-tool, network, workflow, HPC, and end-to-end tests were not run and are not claimed.

## Audit/source conflicts affecting integration

- The integrated prototype's `JobSpec` contains command and Nextflow-command arrays; the target requirement prohibits this, so `JobSpecV1` intentionally uses workflow IDs and typed parameters instead.
- Existing resolver output is an unversioned dataclass with free strings; an adapter and normalization policy are required.
- Existing integrated canonical rows allow only GRCh37/38 and exactly one of beta/OR; post-GWAS models require a p-value and EA/OA while VEP refuses to infer REF/ALT. The new interchange schema preserves optional source reality and imposes operation-specific gates.
- Existing agent action vocabularies differ across GWASStudyAgent and the integrated prototype. Phase 1 defines a single target registry; migration must map old actions explicitly rather than silently treating them as equivalent.
- The integrated compute demo safely uses argument arrays but still permits model-adjacent free command payloads by contract; this does not meet the new no-arbitrary-command boundary.
- The audit's expected authorities match inspected source structure; no evidence was found that weakens the audit's scientific limitations.
