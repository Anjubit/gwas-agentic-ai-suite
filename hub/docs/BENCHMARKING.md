# Benchmark Architecture

All runs use `BenchmarkResultV1`. Suites remain independent; no composite “AI accuracy” score is permitted.

## Scientific suite

Build resolution measures build accuracy, ambiguity/unknown detection, confidence calibration, and conflicting-evidence detection against reviewed truth sets. Harmonisation uses known-answer rows for allele swap, complement, swap+complement, beta sign, OR inversion, EAF inversion, palindromic handling, duplicates, multiallelics, unmapped variants, and liftover. Post-GWAS measures PLINK clumping concordance, locus construction, VEP annotation, gene mapping, and deterministic-ranking reproducibility. Exact reference identities and tool versions are controls.

## Agent suite

Measure action-selection accuracy, bounded task completion, invalid-action rate, guardrail compliance, human-review decisions, retry behavior, recovery from injected tool failures, structured-output validity, provenance completeness, and step count. A successful outcome may be a safe STOP or correct review request.

## Model suite

Every provider/model receives the same fixed task, context, prompt version, allowed actions, parameters, timeout, and retry budget. Measure task success, structured-output validity, tool selection, evidence grounding, citation-identifier validity, unsupported-claim rate, latency, input/output tokens, memory where measurable, cost where applicable, and retries/failures. Local Ollama and cloud providers plug into the same adapter contract. Model names never appear in scientific logic.

## Compute suite

Compare Mac and HPC only for equivalent deterministic workloads. Measure wall time, CPU time, peak RAM, variants processed, throughput, queue time, status, and output equivalence/checksums. Report hardware, environment, references, and tool versions. Queue time is not included in compute wall time without an explicit label.

## Harness controls and storage

The harness fixes dataset, truth-set revision, prompt version, model/provider and parameters, tool versions, checksummed configuration, timeout, retries, allowed actions, machine, execution backend, and random seed where applicable. It creates one result per case/repetition rather than silently aggregating raw observations.

Primary storage is newline-delimited JSON conforming to `BenchmarkResultV1`, partitioned by suite/date/run ID. A derived Parquet table may flatten stable metric fields for analysis, but it must link to immutable raw JSON and artifacts. Statistical summaries must preserve sample count, missing/failure outcomes, distribution, and confidence intervals where appropriate.

No expensive benchmark is executed in Phase 1. Existing historical scores are not imported as validation evidence.

## Phase 2B harmonisation suite

The registry is `benchmarks/truth_sets/harmonisation/manifest.yaml`. Each case records its fixture hash, classification, reference requirement, expected written output, QC/review state, provenance expectation, scientific basis, and review status.

Results must be separated into contract tests, harmoniser unit/regression tests, harmoniser integration tests, synthetic known-answer tests, real reference-backed tests, and skipped/pending scientific tests. `DESIGNED_PENDING_REFERENCE` and `UNRESOLVED_SCIENTIFIC_DECISION` cases are not successes. No aggregate harmonisation accuracy or AI score is calculated.

## Phase 2C post-GWAS suite

Post-GWAS results are separated into contract, identifier/schema regression, adapter integration, real PLINK, and real VEP categories. A case records full H1 and analysis-ready H2 hashes, H2 parent/filter policy, governing-contract hashes, exact PLINK parameters, panel identity/build/ancestry/checksums, VEP execution or precomputed-evidence identity, output hashes, runtime, and failure state.

Synthetic fake-PLINK/precomputed-VEP fixtures test contracts and artifact propagation only. Historical GRCh36 PLINK reproduction tests the existing component but cannot validate the canonical GRCh37/GRCh38 handoff. Real integration requires a reviewed ancestry-matched build-compatible panel; real VEP requires an executable plus registered build-compatible cache and FASTA. No aggregate “post-GWAS accuracy” score is computed.
