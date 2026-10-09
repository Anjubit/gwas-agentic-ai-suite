# CLAUDE.md — gwas-agentic-ai

Master's thesis: **"Design and Evaluation of a Tool-Grounded AI Co-Scientist for Reproducible GWAS Summary-Statistics Workflows"**.
This repo is the **integration hub**: versioned contracts, deterministic gates, provenance, and adapters around the authoritative scientific tools, which live in sibling repos.

## CORE RULE (non-negotiable)

Deterministic bioinformatics tools establish genomic facts: genome build, allele alignment, strand, liftover, and effect/SE
conversions. LLM agents only orchestrate tools, map messy inputs (e.g. column headers), explain results, and retrieve
literature. **An agent must never decide a genomic fact itself.** An LLM-proposed input mapping must pass deterministic value
checks before use, and any disagreement goes to human review, never to the model's preference.

## Repo layout

```
src/gwas_agentic_ai/
  contracts/        Pydantic v2 versioned contracts (build, sumstats, harmonisation, postgwas, evidence, agent, provenance, execution, benchmark)
  tools/build_resolver/   read-only adapter + deterministic gate around gwas-build-agent
  tools/harmonisation/    fail-closed subprocess adapter around the GRCh37 harmoniser runner
  orchestration/actions.py  bounded agent action registry (allowlist)
  guardrails/, provenance/, llm/, agents/, execution/, reporting/   interfaces (mostly Phase-1 stubs)
tests/{contract,agent,integration,scientific,regression}/
benchmarks/truth_sets/{build_resolution,harmonisation}/   manifests + fixtures + reference checksums (GROUND TRUTH, read-only)
docs/               architecture, ADRs, CONTRACTS.md (implemented), contracts_proposal.md (proposed), audit_report.md
```

Authoritative sibling repos (under `<HOME>/`). Import them only through the adapters here:

| Capability | Repo | Notes |
|---|---|---|
| Build resolution | `gwas-build-agent-ready` (`gwas_build_agent`) | deterministic, despite the "agent" name |
| Harmonisation | `gwas-harmonization-main` (`scripts/run_canonical_grch37.py`) | GWASLab 4.1.6; GRCh37 is the only validated target |
| Post-GWAS | `gwas-postgwas` | PLINK clumping, VEP, gene mapping, ranking |
| Study selection / evidence | `GWASAgent` | LangGraph + Ollama |
| Literature retrieval | `literature-evidence-agent-ollama` | to be merged selectively |

Do **not** use `gwas_harmonizer_agent`, `project-3-gwas-ai-agent`, `GWASAgent/multimodel` or `GWASAgent/crewai_multimodel` as
sources of scientific logic. They are superseded prototypes.

## Running tests

Environments are uv-managed and locked (`uv.lock`, `.python-version` = 3.11.15) in the hub, `gwas-harmonization-main` and
`gwas-postgwas`.

```bash
# Hub env (includes the build agent from ../gwas-build-agent-ready as a locked editable path source)
uv sync --extra dev --extra authorities

# Harmoniser env (GWASLab 4.1.6, pysam 0.22.1); run once in the sibling repo
(cd ../gwas-harmonization-main && uv sync)

# Full hub suite, including real build-resolver and real harmoniser adapter runs
GWAS_BUILD_AGENT_ROOT=<REPO_ROOT>/build-resolver \
GWAS_HARMONISER_ROOT=<REPO_ROOT>/harmoniser \
GWAS_HARMONISER_PYTHON=<REPO_ROOT>/harmoniser/.venv/bin/python \
GWAS_HARMONISATION_REFERENCE_ROOT=${GWAS_HARMONISATION_REFERENCE_ROOT} \
.venv/bin/python -m pytest -q

# Harmoniser suite with real references
(cd ../gwas-harmonization-main && GWAS_HARMONIZATION_REFERENCE_BUNDLE=$PWD/reference_bundles/reference-bundle.anju.yaml .venv/bin/python -m pytest -q)
```

Tests marked `scientific_external` or `reference_integration` need reviewed external inputs and **skip, rather than fail**,
without them. Report skips explicitly and never describe them as passes. Strict `xfail` tests document known, unfixed audit
findings. When one starts passing (XPASS), the fix has landed: remove the marker in the same commit.

## Running the pipeline (current state)

There is no end-to-end CLI yet. Current flow:
1. `grch37, grch38 = load_build_references()` (registry `configs/build_references.yaml`; override the directory with `GWAS_BUILD_REFERENCE_ROOT`), then `GenomeBuildResolverAdapter().resolve(BuildResolverRequestV1(..., grch37_reference=grch37, grch38_reference=grch38))` → `BuildResolutionV1`. Coordinate validation is on by default. A label alone is LOW, which leads to HUMAN_REVIEW (DL-001).
2. `evaluate_build_gate(resolution)` → `ALLOW_NEXT_STAGE | HUMAN_REVIEW_REQUIRED | STOP`
3. `AuthoritativeHarmonisationAdapter(...).harmonise(HarmonisationRequestV1(...))` → `HarmonisationManifestV1` + `CanonicalSumstatsV1`

Only `RESOLVED + PROCEED + GRCh37` with the exact input SHA256 may reach the harmoniser.

## Coding conventions

- Python 3.11+, full type hints, `from __future__ import annotations`. Contracts are Pydantic v2 `ContractModel`s: `extra="forbid"`, a versioned `schema_version`, and a new `V2` class for any breaking change (never mutate a V1 schema in place).
- **Deterministic core = pure functions:** no I/O inside transformation functions, no global state, no randomness (if sampling is unavoidable, use a seeded RNG and record the seed), no network, no LLM clients.
- Fail closed: unknown enum values, unexpected tool states, missing row identities or checksum mismatches raise typed errors (`errors.py`). Never coerce them to a default.
- Every tool result carries provenance: tool name + version + git commit, reference IDs + SHA256, input SHA256, UTC timestamp.
- Thresholds live in versioned config or policy objects, never inline magic numbers and never adjustable by an agent.
- Tests: `pytest`, one behaviour per test. A scientific fix needs a truth-set fixture plus a test that reloads the **written artifact** and asserts values, not just in-memory frames. Use `pytest.skip` only for missing external inputs.
- Subprocesses: argument lists only (never `shell=True`), fixed executables, always a timeout.

## Do not

- **Do not put LLM logic inside the build, harmonisation, liftover or QC tools**, or let an LLM choose or override builds, flips, strand, liftover, effect conversions, thresholds or references.
- **Do not invent PMIDs** or any citation identifier. Cite only IDs returned by a retrieval tool in this run; unknown IDs are a validation failure, not a warning.
- **Do not edit benchmark ground truth** (`benchmarks/truth_sets/**`: manifests, fixtures, checksum registries) to make a test pass. Truth changes need a separate, explicitly reviewed commit with a scientific justification.
- **Do not drop data silently.** Every excluded or review-routed variant must carry a machine-readable reason (`qc_dropped_reason` / review bucket), and the counts must reconcile: included + excluded + review = total.
- Do not round or coerce coordinates, alleles or p-values. Reject them with a reason instead.
- Do not treat derived GRCh38 liftover coordinates as GRCh38-validated alleles.
- Do not modify sibling authority repos from here without asking. Do not commit reference data (FASTA/VCF/chain) or results.
- Do not claim MAGMA, LDSC, coloc, fine-mapping or MR capabilities; they are not implemented.
- Ask before changing existing code during audit or review phases.
