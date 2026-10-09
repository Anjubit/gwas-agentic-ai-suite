# Genome Build Resolver Adapter

## Confidence policy (DL-001, 2026-09-30)

- `BuildResolverOptionsV1` defaults to `validate_coordinates=True` and `infer_coordinates=True`. The request then requires both references; `load_build_references()` reads them from `configs/build_references.yaml`. Opting out is explicit and yields label-only results.
- A metadata, header or filename label alone is `LOW` with `requires_review` (`label_only_unvalidated`). A label confirmed by coordinates takes the coordinate confidence. Inconclusive validation stays `LOW` (`coordinate_validation_<status>`), and a disagreement is `AMBIGUOUS` (`label_coordinate_conflict`).
- `HIGH` requires a best match rate ≥ 0.95 and a margin ≥ 0.20.
- Since `gwas-build-agent` 1.3.0, `configs/build_references.yaml` registers a one-off position index (`.gbaidx`) per build, with its own SHA256 and its source table's SHA256. `load_build_references()` uses it by default (`use_index=False` streams the tables). On Howard 2019 (10,000 variants, seed 42), the full stream took 460.2 s and sampled + indexed lookups 1.2 s, with identical match counts (GRCh37 9,863/9,866, GRCh38 0) and an identical sample digest. Index build (one-off): GRCh37 347 s, GRCh38 289 s.
- Since `gwas-build-agent` 1.2.0, coordinate evidence comes from a seeded random sample of the whole file (`BuildResolverOptionsV1.sample_size`, default 10,000; `sample_seed`, default 42), recorded in `diagnostics.sampling`. Results can be cached by input and reference SHA256 (`cache_dir`, or `$GWAS_BUILD_AGENT_CACHE_DIR`), and hits and misses are recorded in `diagnostics.cache`.
- The adapter maps `LOW`, or any `requires_review`, to `HUMAN_REVIEW` whatever the policy says; `BuildGatePolicyV1` rejects `LOW` as a proceed confidence. Review reasons are recorded in `diagnostics.adapter.review_reasons` and in the review request summary.

## Role and authority

`gwas-build-agent` 1.3.0 in the separately maintained `gwas-build-agent-ready` repository remains the authoritative deterministic scientific implementation. Its public resolver class is named `GenomeBuildAgent`; “GenomeBuildResolver” is the architectural capability name. No LLM participates in build inference.

The integration package depends on `BuildResolverPort`, not on resolver dataclasses. `GenomeBuildResolverAdapter` is the only layer that imports `gwas_build_agent`, calls it unchanged, and maps its output into `BuildResolutionV1`. The future Supervisor Agent may consume the resulting contract and deterministic gate outcome, but cannot alter them.

## Discovered public API

- Package/version: `gwas-build-agent` / `1.1.0` (1.0.0 until DL-001); `gwas_build_agent.__version__`.
- CLI entry point: `gwas-build-agent = gwas_build_agent.cli:main`.
- CLI commands: `detect`, `scan`, `build-reference`, `benchmark-catalog`, and `doctor`.
- Public class: `gwas_build_agent.agent.GenomeBuildAgent`.
- Method:

```python
GenomeBuildAgent.detect(
    summary_path,
    *,
    metadata_path=None,
    infer_coordinates=False,
    grch37_reference=None,
    grch38_reference=None,
    sample_size=10000,
    min_evaluable=1000,
    min_match_rate=0.70,
    min_match_rate_difference=0.10,
    validate_coordinates=False,
) -> BuildDetectionResult
```

The result is a mutable dataclass containing `status`, `genome_build`, `confidence`, `method`, `evidence`, `warnings`, `diagnostics`, `requires_review`, and `review_reasons` (the last two since 1.1.0). Evidence is a frozen dataclass containing `source`, `field`, `value`, `normalized_build`, `strength`, and `details`.

## Observed resolver vocabulary

| Resolver field | Observed values |
|---|---|
| status | `BUILD_DETECTED`, `BUILD_INFERRED`, `UNKNOWN`, `AMBIGUOUS`, `ERROR` |
| genome_build | `GRCh37`, `GRCh38`, `OTHER`, `UNKNOWN`, `AMBIGUOUS` |
| confidence | `HIGH`, `MEDIUM`, `LOW`, `NONE` |
| method | `metadata`, `header`, `filename`, `none`, `coordinate_concordance`, `coordinate_inference`, `summary_input`, `reference_loading`, `configuration`, `conflicting_explicit_evidence`, `explicit_vs_coordinate_conflict`, and combined filename/coordinate validation |
| evidence source | `yaml`, `header`, `filename`, `reference` |

Any new or inconsistent state fails closed with `ResolverMappingError`; the adapter does not guess.

## Field mapping

| Existing resolver result | BuildResolutionV1 | Mapping rule |
|---|---|---|
| `status=BUILD_DETECTED/BUILD_INFERRED` + `GRCh37/GRCh38` | `status=RESOLVED`, explicit `genome_build` | Only these exact combinations resolve |
| `BUILD_DETECTED` + `OTHER` | `status=UNSUPPORTED`, `genome_build=null` | Raw `OTHER` retained in diagnostics/evidence; gate STOP |
| `UNKNOWN` + `UNKNOWN` | `status=UNKNOWN`, no build | Human review |
| `AMBIGUOUS` + `AMBIGUOUS` | `AMBIGUOUS` or `CONFLICT` | Conflict methods map to CONFLICT; otherwise AMBIGUOUS; human review |
| `ERROR` + `UNKNOWN` | `ERROR`, no build | STOP |
| confidence HIGH/MEDIUM/LOW | same Phase-1 enum | Preserved exactly |
| confidence NONE | `NOT_APPLICABLE` | Contract vocabulary mapping only |
| method | `method` | Preserved exactly |
| evidence source/field/value/strength/details | `BuildEvidenceV1` | Raw evidence preserved; `value` becomes `observed_value` |
| evidence `normalized_build=OTHER` | `normalized_build=null` plus `details.raw_normalized_build=OTHER` | Avoids inventing a precise unsupported assembly |
| warnings | `warnings` | Copied without semantic rewriting |
| diagnostics | `diagnostics` | Preserved, then namespaced adapter diagnostics are added |
| input file | `input_artifact` | URI, size, and SHA256 computed before execution |
| metadata file | adapter diagnostics + provenance input IDs | URI, size, SHA256; optional |
| supplied reference identities | `references` and provenance reference IDs | Identity is caller-supplied and may be checksum-verified |
| package version/Git | provenance tool identity | Package version required; Git commit recorded when repository root is configured |
| configuration/runtime | `diagnostics.adapter` | Exact resolver options, gate policy, runtime, and immutability result |

## Deterministic gating

The adapter requires `BuildGatePolicyV1`; there is no hidden confidence default. Phase 2A fixtures use a named conservative evaluation policy that allows only resolver `HIGH` confidence for supported GRCh37/GRCh38. This is an operational safety choice for contract validation, not evidence that the resolver thresholds are scientifically calibrated.

| Contract state | Outcome |
|---|---|
| Resolved supported build and confidence explicitly allowed by policy | `ALLOW_NEXT_STAGE` |
| Resolved but confidence not allowed by policy | `HUMAN_REVIEW_REQUIRED` |
| UNKNOWN, AMBIGUOUS, or CONFLICT | `HUMAN_REVIEW_REQUIRED` |
| UNSUPPORTED or ERROR | `STOP` |

`evaluate_build_gate()` creates a blocking `HumanReviewRequestV1` where required. It does not call harmonisation and exposes no model override.

## Metadata and inference behavior retained

The resolver checks nested YAML keys, then header/comments, then weak filename tokens. Strong metadata/header conflict produces AMBIGUOUS. Sidecar filename mismatch is a warning. Malformed or missing metadata generates warnings and may leave the result unknown.

Although the authority can auto-discover sidecars, the adapter requires a discovered sidecar to be resubmitted explicitly. This fail-closed boundary ensures metadata is hashed before execution and checked for mutation; it does not change the resolver's scientific interpretation.

Coordinate inference occurs only when requested and both references are supplied. It reads the first `sample_size` usable rows, converts positions using the existing `int(float(value))` behavior, requires the existing `min_evaluable`, compares exact rsID-coordinate or coordinate-only matches, and applies the existing match-rate/margin thresholds. Coordinate-only inference is capped at MEDIUM. The adapter does not alter any of this behavior.

References may be supported tabular text/gzip resources or resolver-compatible SQLite databases. Missing, empty, corrupt, unsupported, malformed, or unreadable references lead to resolver ERROR results. The adapter additionally requires typed reference identities when paths are supplied and can verify a registered checksum before calling the resolver.

## Failure modes

- Missing/unhashable integration input -> `ResolverInputError`; no contract is fabricated.
- Resolver package/version unavailable -> `ResolverUnavailableError`.
- Resolver raises unexpectedly or returns an unrecognized/inconsistent field -> `ResolverMappingError`.
- Input or metadata SHA changes during execution -> `InputMutationError`.
- Reference identity/build mismatch or requested checksum mismatch -> fail closed.
- A normal resolver UNKNOWN/AMBIGUOUS/ERROR remains a valid contract result with a blocking gate; it is not converted into an exception.

## Scientific limitations retained

- Resolver thresholds require empirical calibration for the target dataset collection.
- Current coordinate sampling and first-N usable-row behavior are unchanged and not scientifically validated here.
- Existing numeric position coercion behavior is unchanged.
- GRCh36 is normalized to `OTHER`; it is not a supported resolved target.
- Reference-backed inference depends on reference quality, coverage, version, contig convention, and identity.
- Build resolution is not harmonisation, liftover, allele checking, or correction.
- Synthetic fixtures validate contracts only. Coordinate scientific tests remain skipped until reviewed real inputs and checksummed paired references are supplied.

## Portable configuration

The adapter contains no user-home, Desktop, Downloads, virtual-environment, or reference paths. The authoritative package must be installed or placed on the environment's Python import path. Repository roots, inputs, metadata, references, and scientific-case registries are explicit parameters or environment-provided test configuration.
