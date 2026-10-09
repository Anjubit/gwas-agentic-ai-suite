# Tool Contracts — Proposal (not implemented)

Status: **PROPOSAL**, 2026-09-30. Nothing in `src/` implements this yet.

> Filename note: this was requested as `docs/contracts.md`. macOS filesystems are case-insensitive, so that path is the
> existing, implemented `docs/CONTRACTS.md`, and writing to it would have overwritten the current catalogue. This proposal
> sits beside it and is meant to be merged into it once accepted.

## Design principles

1. **Extend, don't fork.** Every schema below maps onto an existing V1 Pydantic model where one exists (see the "Maps to" line)
   and adds only what is missing. The new cross-cutting pieces are the **per-fact provenance record**, the **pipeline state
   object**, and a **quantitative review-gate policy**.
2. Every scientific value the pipeline asserts is a `Fact`: a value plus the provenance that produced it. Agents can read
   facts; only tools can write them.
3. All schemas are JSON Schema 2020-12. `additionalProperties: false` everywhere, matching `ContractModel(extra="forbid")`.
4. Schema IDs follow the existing convention `<name>.v1`. A breaking change produces `.v2`.

---

## 1. Shared definitions

### 1.1 Provenance record: `fact_provenance.v1`

Every fact is tagged with `{tool, version, reference, timestamp, input_hash}`, plus the fields needed to make that tag
replayable.

```json
{
  "$id": "fact_provenance.v1",
  "type": "object",
  "additionalProperties": false,
  "required": ["schema_version", "tool", "tool_version", "timestamp", "input_hash", "run_id", "action_id"],
  "properties": {
    "schema_version": {"const": "fact_provenance.v1"},
    "tool":          {"type": "string", "description": "e.g. gwas-build-agent.GenomeBuildAgent, GWASLab.check_ref"},
    "tool_version":  {"type": "string"},
    "tool_git_commit": {"type": ["string", "null"], "pattern": "^[0-9a-f]{40}$"},
    "tool_git_dirty":  {"type": "boolean"},
    "reference": {
      "type": "array",
      "items": {
        "type": "object", "additionalProperties": false,
        "required": ["reference_id", "build", "sha256"],
        "properties": {
          "reference_id": {"type": "string"},
          "build":   {"enum": ["GRCh37", "GRCh38", "GRCh37_to_GRCh38"]},
          "source_version": {"type": "string", "description": "e.g. dbSNP b157, human_g1k_v37"},
          "sha256":  {"$ref": "#/$defs/sha256"}
        }
      }
    },
    "timestamp":   {"type": "string", "format": "date-time", "description": "UTC"},
    "input_hash":  {"$ref": "#/$defs/sha256", "description": "SHA256 of the exact bytes the tool read"},
    "config_hash": {"$ref": "#/$defs/sha256"},
    "parameters":  {"type": "object", "description": "thresholds actually used (e.g. min_match_rate)"},
    "run_id":    {"type": "string"},
    "action_id": {"type": "string"},
    "produced_by": {"const": "deterministic_tool", "description": "Facts can never be produced_by an LLM"}
  },
  "$defs": {"sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}
}
```

Maps to: extends `ProvenanceLinkV1` (`contracts/base.py`), which today links artifact *IDs* rather than hashes and has no
`parameters`. Implementation: a `FactProvenanceV1` model plus a helper `provenance_from(tool_identity, inputs, refs, params)`.
A validator rejects `tool_git_commit is None` unless `run_mode == "development"` (audit M7).

### 1.2 Fact wrapper: `fact.v1`

```json
{
  "$id": "fact.v1",
  "type": "object", "additionalProperties": false,
  "required": ["name", "value", "provenance"],
  "properties": {
    "name":  {"type": "string", "examples": ["genome_build", "grch37_match_rate", "variants_excluded"]},
    "value": {},
    "unit":  {"type": "string"},
    "provenance": {"$ref": "fact_provenance.v1"}
  }
}
```

### 1.3 Tool error (shared)

```json
{"$id": "tool_error.v1", "type": "object", "additionalProperties": false,
 "required": ["code", "message", "retryable"],
 "properties": {"code": {"type": "string"}, "message": {"type": "string"}, "retryable": {"type": "boolean"}}}
```

---

## 2. Tool I/O schemas

Every tool returns `{status, facts[], artifacts[], warnings[], errors[], provenance}`. The per-tool content is listed below.

### 2.1 `build_detector`: maps to `BuildResolverRequestV1` → `BuildResolutionV1`

**Input** `build_detector_input.v1`
```json
{
  "required": ["run_id", "summary_artifact", "grch37_reference", "grch38_reference", "gate_policy_id"],
  "properties": {
    "run_id": {"type": "string"},
    "summary_artifact": {"$ref": "artifact_ref.v1"},
    "metadata_artifact": {"$ref": "artifact_ref.v1"},
    "grch37_reference": {"$ref": "artifact_ref.v1"},
    "grch38_reference": {"$ref": "artifact_ref.v1"},
    "sampling": {
      "type": "object",
      "properties": {
        "strategy": {"enum": ["stratified_per_chromosome", "seeded_reservoir"]},
        "sample_size": {"type": "integer", "minimum": 1000},
        "seed": {"type": "integer"}
      }
    },
    "gate_policy_id": {"type": "string"}
  }
}
```
Change vs. today: both references and coordinate validation are **required** (audit C2). First-N sampling is replaced (M4).

**Output** `build_detector_output.v1`
```json
{
  "required": ["status", "genome_build", "confidence", "method", "match", "gate", "provenance"],
  "properties": {
    "status": {"enum": ["RESOLVED", "UNKNOWN", "AMBIGUOUS", "CONFLICT", "UNSUPPORTED", "ERROR"]},
    "genome_build": {"enum": ["GRCh37", "GRCh38", null]},
    "confidence": {"enum": ["HIGH", "MEDIUM", "LOW", "NOT_APPLICABLE"]},
    "method": {"type": "string"},
    "match": {
      "type": "object", "additionalProperties": false,
      "required": ["mode", "variants_sampled", "variants_evaluable", "grch37_match_rate", "grch38_match_rate", "margin"],
      "properties": {
        "mode": {"enum": ["rsid_coordinate", "coordinate_only", "mixed_rsid_and_coordinate"]},
        "variants_sampled":   {"type": "integer"},
        "variants_evaluable": {"type": "integer"},
        "chromosomes_sampled": {"type": "array", "items": {"type": "string"}},
        "grch37_match_rate": {"type": "number", "minimum": 0, "maximum": 1},
        "grch38_match_rate": {"type": "number", "minimum": 0, "maximum": 1},
        "margin": {"type": "number"}
      }
    },
    "explicit_evidence": {"type": "array", "items": {"$ref": "build_evidence.v1"}},
    "explicit_vs_coordinate": {"enum": ["AGREE", "CONFLICT", "NO_EXPLICIT", "VALIDATION_INCONCLUSIVE"]},
    "gate": {"enum": ["PROCEED", "HUMAN_REVIEW", "STOP"]},
    "provenance": {"$ref": "fact_provenance.v1"}
  }
}
```
Rule: `explicit_vs_coordinate == VALIDATION_INCONCLUSIVE` implies `gate != PROCEED` (audit C1).

### 2.2 `harmonise`: maps to `HarmonisationRequestV1` → `HarmonisationManifestV1` + `CanonicalSumstatsV1`

**Input** `harmonise_input.v1`
```json
{
  "required": ["run_id", "build_resolution", "summary_artifact", "column_mapping", "study", "qc_profile_id", "reference_bundle_id", "palindrome_policy"],
  "properties": {
    "build_resolution": {"$ref": "build_detector_output.v1", "description": "must be RESOLVED+PROCEED and hash-bound to summary_artifact"},
    "summary_artifact": {"$ref": "artifact_ref.v1"},
    "column_mapping": {
      "type": "object", "additionalProperties": false,
      "required": ["fields", "proposed_by", "value_checks"],
      "properties": {
        "fields": {"type": "object", "description": "canonical field -> source column; see CANONICAL_SCHEMA.md"},
        "pvalue_scale": {"enum": ["p", "neglog10p"]},
        "effect_type":  {"enum": ["beta", "odds_ratio"]},
        "ci_level": {"type": "number", "exclusiveMinimum": 0, "exclusiveMaximum": 1},
        "proposed_by": {"enum": ["human", "llm_mapper", "rule_based"]},
        "llm_proposal_ref": {"type": "string", "description": "AgentActionV1 id when proposed_by=llm_mapper"},
        "value_checks": {
          "type": "array",
          "description": "deterministic checks the mapping must pass BEFORE execution (audit C3, M8)",
          "items": {"type": "object", "required": ["check", "passed", "detail"],
            "properties": {
              "check": {"enum": ["pvalue_range_matches_scale", "or_positive", "beta_not_or_like", "beta_or_consistency", "z_from_p_consistency", "eaf_in_unit_interval", "integer_positions"]},
              "passed": {"type": "boolean"}, "detail": {"type": "string"}}}
        }
      }
    },
    "study": {"type": "object", "required": ["study_accession", "study_type"], "properties": {"study_accession": {"type": "string"}, "study_type": {"enum": ["case_control", "quantitative"]}, "n_cases": {"type": "integer"}, "n_controls": {"type": "integer"}}},
    "palindrome_policy": {
      "type": "object", "required": ["mode"],
      "properties": {
        "mode": {"enum": ["exclude_all", "eaf_infer"]},
        "maf_threshold": {"type": "number", "maximum": 0.5, "description": "keep if min(EAF,1-EAF) < threshold, e.g. 0.42"},
        "reference_af_panel_id": {"type": "string"}
      }
    },
    "timeout_seconds": {"type": "integer", "minimum": 1}
  }
}
```
Rule: if `proposed_by == "llm_mapper"`, every `value_checks[*].passed` must be `true`, or the tool returns `HUMAN_REVIEW` without
executing.

**Output** `harmonise_output.v1`
```json
{
  "required": ["status", "row_accounting", "transformations", "artifacts", "gate", "provenance"],
  "properties": {
    "status": {"enum": ["COMPLETED", "COMPLETED_WITH_REVIEW", "FAILED"]},
    "row_accounting": {
      "type": "object", "required": ["total", "included", "excluded", "review", "excluded_by_reason"],
      "properties": {
        "total": {"type": "integer"}, "included": {"type": "integer"}, "excluded": {"type": "integer"}, "review": {"type": "integer"},
        "excluded_by_reason": {"type": "object", "additionalProperties": {"type": "integer"},
          "description": "e.g. invalid_pvalue, strand_ambiguous_requires_review, reference_mismatch, liftover_unmapped"}
      }
    },
    "transformations": {"type": "object", "required": ["NO_CHANGE", "ALLELE_SWAP", "STRAND_COMPLEMENT", "SWAP_AND_COMPLEMENT", "PALINDROME_EAF_FLIPPED", "PALINDROME_UNRESOLVED"], "additionalProperties": {"type": "integer"}},
    "effect_conversions": {"type": "object", "properties": {"beta_from_log_or": {"type": "integer"}, "se_from_ci": {"type": "integer"}, "p_from_neglog10p": {"type": "integer"}}},
    "artifacts": {"type": "array", "items": {"$ref": "artifact_ref.v1"}, "description": "canonical, filtered, review, rejected, dropped_variants_log"},
    "gate": {"enum": ["PROCEED", "HUMAN_REVIEW", "STOP"]},
    "provenance": {"$ref": "fact_provenance.v1"}
  }
}
```
Invariant: `included + excluded + review == total`, and `sum(excluded_by_reason) >= excluded` (one row may carry several reasons).

### 2.3 `liftover` (split out of the harmoniser as its own stage)

**Input** `liftover_input.v1`: `{run_id, canonical_artifact, from_build, to_build, chain: artifact_ref.v1, target_fasta?: artifact_ref.v1, revalidate_alleles: bool}`

**Output** `liftover_output.v1`
```json
{
  "required": ["status", "mapped", "unmapped", "strand_changed", "allele_revalidated", "artifacts", "provenance"],
  "properties": {
    "status": {"enum": ["COMPLETED", "FAILED"]},
    "mapped": {"type": "integer"}, "unmapped": {"type": "integer"},
    "unmapped_by_reason": {"type": "object", "additionalProperties": {"type": "integer"}},
    "strand_changed": {"type": "integer", "description": "segments on the minus strand in the chain; alleles must be complemented"},
    "allele_revalidated": {"type": "boolean", "description": "false => output is COORDINATE_ONLY and must not feed VEP"},
    "output_label": {"enum": ["COORDINATE_ONLY", "REFERENCE_VALIDATED"]},
    "artifacts": {"type": "array", "items": {"$ref": "artifact_ref.v1"}},
    "provenance": {"$ref": "fact_provenance.v1"}
  }
}
```

### 2.4 `qc_report`

**Input:** `{run_id, harmonise_output, liftover_output?, gate_policy_id}`

**Output** `qc_report.v1`
```json
{
  "required": ["metrics", "gate_evaluations", "overall_gate", "artifacts", "provenance"],
  "properties": {
    "metrics": {"type": "array", "items": {"$ref": "fact.v1"},
      "description": "fraction_excluded, fraction_review, fraction_palindromic, lambda_gc, n_genome_wide_significant, eaf_vs_reference_af_r, beta_se_p_consistency_rate"},
    "gate_evaluations": {"type": "array", "items": {"$ref": "gate_evaluation.v1"}},
    "overall_gate": {"enum": ["PROCEED", "HUMAN_REVIEW", "STOP"]},
    "artifacts": {"type": "array", "items": {"$ref": "artifact_ref.v1"}, "description": "HTML/JSON report, plots"},
    "provenance": {"$ref": "fact_provenance.v1"}
  }
}
```

### 2.5 `pubmed_search`: maps to the `EvidenceBundleV1` retrieval half

**Input** `pubmed_search_input.v1`: `{run_id, query: string, query_origin: "template"|"llm_expanded", genes?: [string], variants?: [string], max_results: int ≤ 100, date_range?: {from, to}}`

**Output** `pubmed_search_output.v1`
```json
{
  "required": ["query", "endpoint", "retrieved_at", "records", "provenance"],
  "properties": {
    "query": {"type": "string"},
    "endpoint": {"type": "string", "examples": ["eutils.ncbi.nlm.nih.gov/esearch+efetch"]},
    "retrieved_at": {"type": "string", "format": "date-time"},
    "total_hits": {"type": "integer"},
    "records": {"type": "array", "items": {
      "type": "object", "additionalProperties": false,
      "required": ["pmid", "title", "year", "content_scope", "content_sha256"],
      "properties": {
        "pmid": {"type": "string", "pattern": "^[1-9][0-9]{0,8}$"},
        "doi": {"type": "string"}, "pmcid": {"type": "string"},
        "title": {"type": "string"}, "year": {"type": "integer"},
        "content_scope": {"enum": ["metadata", "abstract", "full_text_oa"]},
        "content_sha256": {"$ref": "#/$defs/sha256"},
        "publication_type": {"type": "array", "items": {"type": "string"}},
        "is_retracted": {"type": "boolean"}
      }}},
    "provenance": {"$ref": "fact_provenance.v1"}
  }
}
```
**Citation rule** (enforced by `VALIDATE_EVIDENCE`, not by the prompt): every PMID in any LLM output must be in
`records[*].pmid` for **this run** *and* must have been included in the prompt context. Otherwise the output is rejected
(audit M6). Semantic support is recorded separately as SUPPORTED/PARTIAL/UNSUPPORTED/INSUFFICIENT_EVIDENCE.

### 2.6 `post_gwas_step`: maps to `PostGWASResultV1`

**Input** `post_gwas_input.v1`
```json
{
  "required": ["run_id", "canonical_artifact", "genome_build", "operation", "parameters"],
  "properties": {
    "canonical_artifact": {"$ref": "artifact_ref.v1", "description": "must be the filtered, REFERENCE_VALIDATED artifact with zero review rows"},
    "genome_build": {"enum": ["GRCh37", "GRCh38"]},
    "operation": {"enum": ["PLINK_CLUMP", "LOCUS_CONSTRUCTION", "VEP_ANNOTATE", "POSITIONAL_GENE_MAP", "DETERMINISTIC_RANK"]},
    "ancestry": {"type": "string"},
    "ld_reference": {"$ref": "artifact_ref.v1"},
    "parameters": {"type": "object", "description": "operation-specific, validated by a per-operation schema, e.g. clump_p1, clump_r2, clump_kb"}
  }
}
```
**Output:** `{status, operation, n_input_variants, n_loci?, n_genes?, artifacts[], limitations[], gate, provenance}`. Ranking
output is labelled `deterministic_prioritisation` and never a probability.

---

## 3. Shared pipeline state: `pipeline_state.v1`

One object, append-only, owned by the orchestrator. Agents get a **read-only projection** of it and may only emit
`AgentActionV1` (see `ACTION_SPACE.md`).

```json
{
  "$id": "pipeline_state.v1",
  "type": "object", "additionalProperties": false,
  "required": ["run_id", "created_at", "stage", "status", "inputs", "facts", "stage_results", "actions", "reviews", "run_manifest_ref"],
  "properties": {
    "run_id": {"type": "string"},
    "created_at": {"type": "string", "format": "date-time"},
    "stage": {"enum": ["INPUT", "BUILD", "HARMONISE", "LIFTOVER", "QC", "POST_GWAS", "LITERATURE", "SYNTHESIS", "REPORT", "DONE"]},
    "status": {"enum": ["RUNNING", "AWAITING_REVIEW", "STOPPED", "FAILED", "COMPLETE"]},
    "inputs": {"type": "array", "items": {"$ref": "artifact_ref.v1"}},
    "facts": {
      "type": "object",
      "description": "Keyed by fact name. Write-once per run; a correction appends a new Fact with 'supersedes'.",
      "additionalProperties": {"type": "array", "items": {"$ref": "fact.v1"}}
    },
    "stage_results": {
      "type": "object", "additionalProperties": false,
      "properties": {
        "build": {"$ref": "build_detector_output.v1"},
        "harmonise": {"$ref": "harmonise_output.v1"},
        "liftover": {"$ref": "liftover_output.v1"},
        "qc": {"$ref": "qc_report.v1"},
        "post_gwas": {"type": "array", "items": {"$ref": "post_gwas_output.v1"}},
        "literature": {"type": "array", "items": {"$ref": "pubmed_search_output.v1"}},
        "evidence": {"$ref": "evidence_bundle.v1"}
      }
    },
    "actions": {"type": "array", "items": {"$ref": "agent_action.v1"}, "description": "ordered, with linked observations"},
    "reviews": {"type": "array", "items": {"$ref": "human_review_request.v1"}},
    "pending_review_id": {"type": ["string", "null"]},
    "step_count": {"type": "integer"}, "max_steps": {"type": "integer"},
    "run_manifest_ref": {"$ref": "artifact_ref.v1"}
  }
}
```

Invariants (enforced in code, not only documented):
- `facts[*].provenance.produced_by == "deterministic_tool"`. There is no code path from `AgentActionV1` to `facts`.
- `status == AWAITING_REVIEW` if and only if `pending_review_id != null`; no action except `REQUEST_HUMAN_REVIEW`/`STOP` is available in that state.
- A stage result's input hash must equal the previous stage's output artifact hash (hash chaining).
- Maps to: replaces the informal `CoScientistState` (`GWASAgent/gwas-coscientist-integrated/.../state.py`) and embeds `RunManifestV1`.

---

## 4. Human-review gate

### 4.1 Policy: `review_gate_policy.v1` (versioned config; agents cannot edit it)

| ID | Condition | Stage | Outcome |
|---|---|---|---|
| G1 | `max(grch37_match_rate, grch38_match_rate) < 0.90` | build | HUMAN_REVIEW |
| G2 | `margin < 0.20`, or both rates ≥ 0.90 (non-discriminating sample) | build | HUMAN_REVIEW |
| G3 | `variants_evaluable < 1000` | build | HUMAN_REVIEW |
| G4 | Explicit build label ≠ coordinate call, or validation requested but inconclusive | build | HUMAN_REVIEW |
| G5 | Build is GRCh36/other, or resolver ERROR | build | STOP |
| G6 | `excluded / total > 0.05` | harmonise | HUMAN_REVIEW |
| G7 | `review / total > 0.05` | harmonise | HUMAN_REVIEW |
| G8 | `reference_mismatch / total > 0.01`, suggesting a wrong build or reference | harmonise | STOP |
| G9 | Any required column unmapped, a column mapped by LLM with confidence below the policy, two candidate columns for one field, or any failed `value_checks` | mapping | HUMAN_REVIEW |
| G10 | Declared `pvalue_scale` contradicted by the value range | mapping | STOP |
| G11 | Palindromic fraction > 0.20 with `palindrome_policy.mode = eaf_infer` and no reference AF panel | harmonise | HUMAN_REVIEW |
| G12 | `unmapped / total > 0.05` on liftover | liftover | HUMAN_REVIEW |
| G13 | Clumping requested without matching ancestry and a checksummed LD panel | post-GWAS | STOP |
| G14 | Any LLM output cites an identifier not in this run's retrieval records | literature | Reject; after 1 retry, HUMAN_REVIEW |
| G15 | Same tool fails twice (retryable) or `step_count ≥ max_steps` | any | HUMAN_REVIEW |
| G16 | `tool_git_commit` missing or dirty in a non-development run | any | HUMAN_REVIEW |

All thresholds are placeholders to calibrate against the truth sets. They are **not** validated values, and the calibration
itself is a thesis result.

### 4.2 Gate evaluation record: `gate_evaluation.v1`

```json
{
  "required": ["gate_id", "policy_version", "observed", "threshold", "outcome", "evaluated_at"],
  "properties": {
    "gate_id": {"type": "string", "pattern": "^G[0-9]+$"},
    "policy_version": {"type": "string"},
    "observed": {"type": "number"}, "threshold": {"type": "number"},
    "outcome": {"enum": ["PASS", "HUMAN_REVIEW", "STOP"]},
    "evaluated_at": {"type": "string", "format": "date-time"}
  }
}
```

Every gate is evaluated and recorded, including passes, so reviewers and the benchmark can see why a run was allowed to
proceed. A triggered gate creates a `HumanReviewRequestV1` (existing model) with new reasons `EXCESSIVE_VARIANT_LOSS`,
`LOW_BUILD_MATCH_RATE`, `AMBIGUOUS_COLUMN_MAPPING`, `FAILED_VALUE_CHECK` and `UNGROUNDED_CITATION` added to
`HumanReviewReason`. A review decision appends a `HumanInterventionV1` and never mutates a prior artifact.

---

## 5. Migration sketch (for discussion)

1. Add `FactProvenanceV1`, `FactV1`, `GateEvaluationV1`, `ReviewGatePolicyV1` to `contracts/` (additive, no V1 breakage).
2. Emit facts from the two existing adapters (build: rates, margin, evaluable; harmonise: row accounting, transformations).
3. Add `PipelineStateV1` and a minimal deterministic controller that enforces the invariants in §3.
4. Only then introduce the LLM column-mapper (behind G9/G10) and the PubMed tool (behind G14).
