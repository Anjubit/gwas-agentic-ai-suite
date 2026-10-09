# Phase 2A Report — Genome Build Resolver Adapter

Date: 2026-09-29

Scope: read-only integration of the existing deterministic GenomeBuildResolver capability; no harmonisation or later-stage integration.

## 1. Files changed

Modified Phase-1 files:

- `README.md`
- `pyproject.toml`
- `docs/ARCHITECTURE.md`
- `docs/CONTRACTS.md`
- `docs/GUARDRAILS.md`
- `docs/MIGRATION_PLAN.md`
- `benchmarks/scientific/README.md`
- `src/gwas_agentic_ai/contracts/agent.py`

Added:

- this report and `docs/BUILD_RESOLVER_ADAPTER.md`;
- `src/gwas_agentic_ai/tools/build_resolver/` port, adapter, gating, and errors;
- `src/gwas_agentic_ai/benchmarks/build_resolver.py`;
- `benchmarks/scientific/run_build_resolver_truth_set.py`;
- `benchmarks/truth_sets/build_resolution/` manifest, documentation, and fixtures;
- build-resolver integration and scientific test directories.

No file in `<REPO_ROOT>/build-resolver` was changed. Its Git state remains commit `3dcb3b1ec084a8c516b8fab428cbe585ea4aee9d` on `main`, with the pre-existing untracked `hpc_build_runner.py` reported by the Phase-1 audit.

## 2. Adapter architecture

All integration consumers depend on `BuildResolverPort.resolve(BuildResolverRequestV1) -> BuildResolutionV1`. Only `GenomeBuildResolverAdapter` imports and calls the implementation-specific package. It computes input/metadata hashes before execution, optionally verifies registered reference checksums, calls the resolver unchanged, verifies input immutability, strictly maps the observed vocabulary, and records provenance.

`evaluate_build_gate()` deterministically produces ALLOW_NEXT_STAGE, HUMAN_REVIEW_REQUIRED, or STOP. It creates a blocking `HumanReviewRequestV1` where needed. It performs no harmonisation and offers no LLM override.

## 3. Existing resolver API discovered

The authority is package `gwas-build-agent` version 1.0.0. The public class is `gwas_build_agent.agent.GenomeBuildAgent`; the CLI entry point is `gwas-build-agent = gwas_build_agent.cli:main`. `detect()` accepts summary/metadata paths, coordinate-inference and validation flags, paired GRCh37/38 reference paths, sample size, minimum evaluable count, minimum match rate, and minimum match-rate difference.

It returns `BuildDetectionResult(status, genome_build, confidence, method, evidence, warnings, diagnostics)`. Observed statuses are BUILD_DETECTED, BUILD_INFERRED, UNKNOWN, AMBIGUOUS, and ERROR. Builds are GRCh37, GRCh38, OTHER, UNKNOWN, and AMBIGUOUS. Confidence is HIGH, MEDIUM, LOW, or NONE.

## 4. Contract mapping

BUILD_DETECTED/BUILD_INFERRED with GRCh37/38 maps to RESOLVED. BUILD_DETECTED with OTHER maps to UNSUPPORTED and STOP. UNKNOWN maps to UNKNOWN/review. AMBIGUOUS conflict methods map to CONFLICT/review; other ambiguity maps to AMBIGUOUS/review. ERROR maps to ERROR/STOP. NONE confidence maps only to the contract label NOT_APPLICABLE. Every raw warning and evidence item is retained. Unrecognized or internally inconsistent values raise `ResolverMappingError`.

The required gate policy prevents an implicit confidence cutoff. The Phase-2A fixture run used the named `phase2a-conservative-high-confidence` policy, allowing only HIGH confidence for GRCh37/38. This operational test policy is not scientifically calibrated.

## 5. Truth-set fixtures

The registry has 12 cases:

- eight executable SYNTHETIC CONTRACT FIXTURE cases: GRCh37/38 metadata, GRCh37/38 header, filename-only, unknown, explicit conflict, and unsupported OTHER;
- one REAL SCIENTIFIC VALIDATION FIXTURE candidate for the existing Howard input, disabled pending a portable approved paired reference bundle;
- three disabled synthetic coordinate placeholders for GRCh38, insufficient evaluability, and near-tie ambiguity.

Every record has fixture identity, expected build/decision, reason, source, review status, input SHA256, and reference requirement. Synthetic fixtures are explicitly not biological validation. Coordinate placeholders cannot be enabled by the committed manifest.

## 6. Tests executed

Phase-1 baseline before changes:

- Git commit: `dbb35b0fdae312f6daf39d6e6265c219cff617bd`
- Git status: clean
- Python: 3.11.15
- Result: 20 collected, 20 passed

Final separated results:

- CONTRACT/ARCHITECTURE: 20 passed
- BUILD-RESOLVER INTEGRATION: 23 passed
- SCIENTIFIC COORDINATE: 0 passed, 0 failed, 4 skipped
- COMPLETE SUITE: 43 passed, 0 failed, 4 skipped

Tests cover real-adapter mapping, contract validation, unknown/unsupported states, warning/evidence preservation, explicit gating, review generation, immutability checks, unexpected-state failure, implicit-sidecar failure, tool/input/metadata/reference provenance, checksum verification, known metadata/header cases, fixture hashes, and benchmark-record shape.

## 7. Exact truth-set result counts

The deterministic truth-set runner produced:

- PASSED: 8 synthetic contract cases
- FAILED: 0
- ERROR: 0
- SKIPPED: 4 coordinate scientific cases

The eight passes are per-fixture contract behavior, not an aggregate accuracy estimate. No global “AI accuracy” or scientific accuracy score was computed.

## 8. Scientific validation performed

The authoritative resolver was executed unchanged for explicit metadata, header, filename, unknown, conflict, and unsupported-build contract fixtures. These executions confirm the adapter boundary and gate behavior for controlled synthetic inputs. The adapter's mapping of existing resolver outputs and its preservation of evidence/warnings/provenance were validated.

## 9. Scientific validation not performed

No reference-backed GRCh37/GRCh38 coordinate inference was scientifically validated. The historical Howard result was not rerun because its paired references are outside a portable approved checksummed registry, and the audited GRCh38 project references are incomplete/mismatched. No threshold calibration, sampling-bias analysis, randomized/stratified sampling comparison, reference-quality validation, harmonisation, liftover, or allele processing was performed.

## 10. Provenance captured

Each adapter result can record resolver name/version/repository/Git commit, input URI/size/SHA256, explicit metadata URI/size/SHA256, reference identities and registered artifacts/checksums, exact resolver configuration, named gate policy, runtime, warnings, decision, action/run IDs, and immutability verification. Implicitly discovered metadata fails closed until resubmitted explicitly so it can be hashed before execution.

## 11. Unresolved issues

1. Resolver thresholds remain uncalibrated for the intended GWAS collection.
2. The first-N usable-row sampling strategy and numeric position coercion remain unchanged and unvalidated.
3. The named HIGH-only gate policy requires scientific/governance approval; it is not encoded as a universal default.
4. A complete, checksummed, contig-validated paired GRCh37/GRCh38 reference registry is unavailable.
5. A reviewed real GRCh38 coordinate input is unavailable.
6. The historical Howard GRCh37 result depends on external reference paths without an accepted immutable reference manifest.
7. GRCh36 remains `OTHER`, not a supported resolved target.
8. The adapter currently requires auto-discovered sidecars to be passed explicitly for pre-execution hashing.
9. Packaging/deployment must install the authoritative resolver separately; no source copy was vendored.

## 12. Discrepancy with INTEGRATION_AUDIT.md

No material discrepancy weakens the audit. Inspection confirmed version 1.0.0, the exact defaults, first-N sampling, `int(float(position))`, coordinate-only MEDIUM cap, deterministic/no-LLM operation, reference-provider requirements, and unsupported builds mapping to OTHER. One naming clarification is that the concrete public class is `GenomeBuildAgent`, while GenomeBuildResolver is the architectural capability name. The audit's warning about threshold/sampling validation remains unresolved.

## 13. Recommended Phase 2B task

After approving the build gate policy and reference-registry requirements, implement only the harmoniser correction-validation boundary: add immutable row IDs and known-answer tests proving that EA/OA changes, beta sign, OR inversion, EAF inversion, REF/ALT assignments, rsID reconciliation, and liftover coordinates propagate into the exact artifact written by `<REPO_ROOT>/harmoniser`. Do not connect post-GWAS or an agent until that artifact-level scientific gate passes.

## Scientific limitations retained

- Resolver thresholds require calibration.
- Existing coordinate sampling behavior is unchanged.
- Sampling strategy has not been scientifically validated.
- GRCh36 is not a supported resolved target.
- Reference-backed inference depends on reference quality and identity.
- Build resolution is not harmonisation.
