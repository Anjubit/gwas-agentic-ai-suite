# Repository Audit — Tool-Grounded GWAS AI Co-Scientist

Audit date: 2026-09-30 · Mode: read-only (no source code modified) · Auditor: Claude Code (Opus 5.5)

## 0. Scope and how "the repo" was defined

The thesis system is spread across several sibling repositories under `<HOME>`. `gwas-agentic-ai` (this repo) is the
integration hub; it wraps the authoritative deterministic tools through adapters. The audit therefore covers:

| Role | Path | Git state at audit |
|---|---|---|
| Integration hub (contracts, gates, adapters) | `gwas-agentic-ai` | `main` @ `0d7b19c`, clean |
| Build resolver (authority) | `gwas-build-agent-ready` | `main` @ `3dcb3b1`; untracked `hpc_build_runner.py` |
| Harmoniser (authority) | `gwas-harmonization-main` | `phase2b/harmonisation-correction` @ `80e3135` |
| Post-GWAS (authority) | `gwas-postgwas` | **unborn branch — no commits**, all files staged only |
| Deterministic build→harmonise orchestrator | `gwas-orchestrator` | `02cc9c7` |
| LLM agents (study selection, evidence, co-scientist) | `GWASAgent/src`, `GWASAgent/gwas-coscientist-integrated`, `GWASAgent/{multimodel,crewai_multimodel}` | prototypes |
| Literature agent (PubMed/EuropePMC) | `literature-evidence-agent-ollama` | prototype |
| Superseded harmoniser prototype | `gwas_harmonizer_agent` | not an authority |

Paths below are relative to `<HOME>/`.

## Status (updated 2026-09-30)

Fixes live on local branches only (never pushed). The baseline for every repo is tag `audit-baseline-2026-09-30`
(`docs/repo_map.md`). Branches stack within each repo, as listed there. The Phase 2B rerun is in `docs/PHASE2B_RERUN.md`.

| ID | Severity | Finding | Status | Where |
|---|---|---|---|---|
| C1 | Critical | Inconclusive coordinate validation fell through to HIGH | **Fixed** | build-agent `fix/build-confidence` `7db5375` (v1.1.0); hub `9f2343d` |
| C2 | Critical | Build could PROCEED on a label alone | **Fixed**: policy change, decision DL-001 (to confirm with supervisor) | build-agent `7db5375`; hub truth set v2 `fd60bf4`, gate/defaults/reference registry `9f2343d` |
| C3 | Critical | P-value scale inferred from the column name | **Fixed**, refined by DL-002: a column-level contradiction (≥ 5 rows and ≥ 0.1 %) escalates, isolated values are row exclusions, truth case 19 is kept. Still open: −log10p > ~308 underflow | harmoniser `5ef8656`, `11ddb06`; hub `d65ea2e`, `e5e8796` |
| M1 | Major | Palindromes swapped before review | **Fixed**: original values are kept and quarantined (`palindromic_ambiguous`); the strict xfail is now a passing test; dtype follow-up `ede0af1` | harmoniser `fix/palindromes` `9eeef57`, `ede0af1` |
| M2 | Major | No EAF-based palindrome rule | **Implemented, default OFF**: MAF ≤ 0.42 and agreement with the 1000G AF from the bundle's `grch37.af`, logged per variant. That VCF is not yet in the hub checksum registry, so enabling the rule through the hub needs a registry entry | harmoniser `9eeef57` |
| M3 | Major | No dropped-fraction gate | **Fixed** (DL-003): more than 5 % excluded (palindromes reported separately) sets `requires_review` with a per-reason breakdown; the hub adapter fails closed and copies it into the manifest | harmoniser `43bf21c`; hub `e4168ca` |
| M4 | Major | First-N sampling; thresholds | **Fixed**: seeded reservoir sample (10,000, seed 42) recorded in provenance, plus a checksum-keyed cache. First-run runtime is unchanged because the reference scan dominates (343–454 s on Howard); a cached rerun takes about 1–2 s | build-agent `perf/seeded-sampling` `a8fc43a` (v1.2.0); hub `021f4d7` |
| M5 | Major | Broken env, no lock files | **Fixed**: Python 3.11.15 uv locks; the real-reference tests run. The adapter also no longer resolves the venv interpreter symlink | harmoniser `db4879f`; hub `0e4621e`, `122958b`; post-GWAS `2e7543f` |
| M6 | Major | Invented citations not blocked | **Fixed**: claims citing PMIDs that PubMed did not return in the run (or that were not in the prompt) are removed and marked UNSUPPORTED; all PMID formats detected; cited/verified/blocked counts reported | literature agent `fix/pmid-grounding` `62dab38` |
| M7 | Major | Provenance without commits | **Partial**: all repos committed and tagged; stale dirty-state test fixed. Adapter fail on `git_commit=None` still open | tags; hub `7ca7502` |
| M8 | Major | No beta/OR sanity checks | Open | — |
| M9 | Major | Positions silently rounded | **Partial**: harmoniser fixed. Build resolver `int(float())` truncation (`coordinate_inference.py:102`) still open | harmoniser `5ef8656` |
| m1–m9 | Minor | see §3 | Open | — |

**Ground-truth conflict (resolved by DL-002):** truth case `19_invalid_p_value` stays unchanged. Only a column-level
contradiction escalates; a single p = 1.2 is excluded as `invalid_pvalue`. This is tested on the exact fixture bytes.

## 1. Repo map

### 1.1 Agent framework
- **LangGraph** is the orchestration framework for the LLM agents (`GWASAgent/src/gwas_agent/agents/gwas_study_agent.py`, `GWASAgent/gwas-coscientist-integrated/src/gwas_coscientist/orchestration/graph.py`) and the deterministic orchestrator (`gwas-orchestrator`).
- **Ollama (local models)** is the LLM backend, called with a JSON schema (`gwas_study_agent.py:1248-1295`, temperature 0, seed 42).
- CrewAI (`GWASAgent/crewai_multimodel`) and a custom supervisor (`GWASAgent/multimodel`) are earlier prototypes and are not on the thesis path.
- The hub itself has **no LLM code**. It defines Pydantic v2 contracts, a bounded action registry (`src/gwas_agentic_ai/orchestration/actions.py`) and the `llm/`/`agents/` interfaces only.

### 1.2 Entry points
| Component | Entry point |
|---|---|
| Build resolver | CLI `gwas-build-agent` → `gwas_build_agent/cli.py`; library `GenomeBuildAgent.detect()` (`agent/genome_build_agent.py:40`) |
| Harmoniser | `scripts/run_canonical_grch37.py:652 main()` (the governed path); legacy `scripts/harmonize_gwas.py`, `src/gwas_pipeline/cli.py` |
| Hub build adapter | `gwas_agentic_ai.tools.build_resolver.GenomeBuildResolverAdapter.resolve()` + `gating.evaluate_build_gate()` |
| Hub harmonisation adapter | `gwas_agentic_ai.tools.harmonisation.AuthoritativeHarmonisationAdapter` (subprocess to the runner, `adapter.py:197`) |
| Study agent | `GWASAgent/src/gwas_agent/agents/gwas_study_agent.py:2264 cli_main` |
| Literature agent | `literature-evidence-agent-ollama/src/litagent/runner.py:73 execute_ask` |

### 1.3 Prompts, configs, tests, data
- **Prompts:** the study agent's prompt is built inline in `gwas_study_agent.py:1483 build_decision_prompt` and has no recorded prompt version. The co-scientist prompts are markdown files in `GWASAgent/gwas-coscientist-integrated/prompts/*.md`, versioned only through git; `agents/base.py:8` declares a `prompt_version` string that is set by hand. The literature agent's prompt is inline in `litagent/llm_reasoning.py:11-24` and is unversioned. The evaluator prompt is the only one with a pinned ID (`GWASAgent/src/gwas_agent/constants.py:8`).
- **Configs:** harmoniser `configs/` (mapping, study, QC profile YAMLs) and `reference_bundles/*.yaml`. Hub `configs/` is placeholder-only.
- **Truth sets / benchmarks:** `gwas-agentic-ai/benchmarks/truth_sets/{build_resolution,harmonisation}` with manifests and SHA256s.
- **Data / references:** GRCh37 FASTA (`human_g1k_v37`), dbSNP b157 GRCh37.p13, and the hg19→hg38 chain are registered in `benchmarks/truth_sets/harmonisation/reference_checksums.yaml`, marked `CHECKSUMMED_NOT_INDEPENDENTLY_CURATED`.

## 2. Agents: tool calls and core-rule compliance

| Agent | LLM? | Tools called | Can the LLM set a genomic fact? |
|---|---|---|---|
| Build resolver (`GenomeBuildAgent`) | **No** (deterministic, despite the name) | metadata/header/filename detectors, `infer_from_coordinates` (rsID/position vs. two reference indexes) | No |
| Harmoniser (`run_canonical_grch37.py`) | **No** | GWASLab 4.1.6 `basic_check`, `check_ref`, `flip_allele_stats`, `assign_rsid`, `liftover`; local `apply_qc` | No |
| Hub adapters + build gate | No | the two tools above | No |
| Study-selection agent (`gwas_study_agent.py`) | Yes (Ollama) | GWAS Catalog search/inspect/resolve/acquire/validate/assess/prepare | **No.** The output schema is `{action ∈ allowlist, study_accession, reason}` (`:1248-1273`), with extra keys rejected (`:1362`). `genome_build` is copied only from tool results (`:1166-1169`, `:1991`, `:2027`). The prompt says observations are authoritative (`:1519`). |
| Co-scientist graph | Yes | handlers injected per action; hypothesis/critic/ranking agents | No: `DETECT_BUILD`/`HARMONISE` are only executed by injected deterministic handlers (`graph.py:69-70`); with no handler, the graph **blocks** (`:87-89`) |
| Literature agent (`litagent`) | Yes | PubMed efetch, EuropePMC, arXiv | Not a genomic-fact risk; it is a **citation-fabrication** risk (see M6) |
| `gwas_harmonizer_agent` (superseded) | Optional Ollama, explanation only (`agent.py:111-113`) | own harmoniser | No, but it duplicates harmonisation logic (see m9) |

**Result: no CORE-RULE VIOLATIONS were found.** No LLM output reaches build, allele-flip, strand, liftover or effect-conversion
logic in the audited code. The scientific defects below are all in deterministic code. They are still ranked Critical when they
produce wrong science silently.

## 3. Findings

### Critical

**C1. A requested coordinate validation can fail silently and still return HIGH confidence.**
`gwas-build-agent-ready/src/gwas_build_agent/agent/genome_build_agent.py:112-151`
When `validate_coordinates=True` and metadata or header evidence gives a build, `detect()` only uses the validation result if it
is `GRCh37` or `GRCh38` (`:112`). If validation returns UNKNOWN (too few evaluable variants), AMBIGUOUS or ERROR (reference
failed to load), control falls through to `return explicit` at `:151`. The validation warnings and diagnostics are discarded.
*Reproduced:* a metadata-declared GRCh37 file with validation against non-overlapping references returned
`BUILD_DETECTED / GRCh37 / HIGH / metadata` with **zero warnings** and no validation diagnostics. The hub maps this to
`RESOLVED/HIGH`, which gives `PROCEED`.
*Fix:* after `:112`, add a branch `elif should_validate:` that downgrades the result to `confidence="LOW"`, sets
`method="explicit_unvalidated"`, appends the validation warnings, and stores `diagnostics["coordinate_validation"]`. Add a
regression test with a reference whose overlap is below `min_evaluable`.

**C2. The build can reach PROCEED on a text label alone, with no reference-backed evidence.**
`gwas-build-agent-ready/src/gwas_build_agent/tools/evidence_combiner.py:28-29` assigns `HIGH` to any metadata or header label.
`gwas-agentic-ai/src/gwas_agentic_ai/tools/build_resolver/interface.py:19-20` defaults both `infer_coordinates` and
`validate_coordinates` to `False`. A sidecar YAML that says `GRCh37` is therefore enough to authorise harmonisation.
Mislabelled GWAS Catalog/consortium metadata is a known failure mode. The thesis method requires rsID/position matching with a
match rate.
*Fix:* in the hub, make `validate_coordinates=True` mandatory for any request whose gate policy can return `PROCEED`. Validate
this in `BuildResolverRequestV1` with a model validator, and require both references. Cap label-only evidence at `MEDIUM`, and
put only `HIGH` in the default `BuildGatePolicyV1.proceed_confidences`.

**C3. The p-value scale is inferred from the column *name* only, which silently produces wrong p-values.**
`gwas-harmonization-main/src/gwas_pipeline/harmonize.py:178-184`
*Reproduced:*
- A column named `P` that holds −log10 values is passed through unchanged. −log10p = 0.5 becomes p = 0.5 (the true value is
  0.316). Values above 1 are later dropped as `invalid_pvalue`, so the significant hits disappear and the non-significant rows
  keep wrong p-values.
- A column named `log10_p` that holds *signed* log10 values (−7.3) becomes p = 1.99e7.

*Fix:* add an explicit `pvalue_scale: p | neglog10p` field to the mapping config. It is required whenever the column name is
not a canonical p-name. Add a deterministic value check: any value > 1 means the column cannot hold raw p; any value < 0 means
it cannot hold −log10p. A conflict between the declared scale and the observed values should STOP. Also underflow: when
−log10p > 308, keep −log10p as its own column instead of producing p = 0.

### Major

**M1. (Plausible; needs a runtime check) Palindromic rows are allele-swapped in the canonical artifact before they are routed to review.**
`gwas-harmonization-main/scripts/run_canonical_grch37.py:764-775`. GWASLab `_flip_allele_stats`
(`gwaslab/qc/qc_fix_sumstats.py:1730ff`) swaps every row whose status digit 6 ∈ {3,5}. That includes A/T and C/G SNPs, whose
digit 6 comes from a reference comparison that cannot distinguish a swap from a strand flip. QC then flags these rows
(`qc.py:87`, runner `:343-385`) and excludes them only from the *filtered* output. The unfiltered canonical artifact and the
review table therefore carry possibly wrong EA/OA, beta and EAF for palindromes.
*Fix:* snapshot the pre-flip values for palindromic rows and restore them after flipping, or mask them out of the
`flip_allele_stats` call. Add a truth-set case: an A/T SNP where EA equals the reference base.

**M2. Palindromic SNPs have no EAF-based resolution: all A/T and C/G SNPs are excluded.**
`gwas-harmonization-main/src/gwas_pipeline/qc.py:21,87-91`. Excluding every palindrome removes roughly 10–15% of typical
array/imputed SNPs. That breaks the thesis requirement ("EAF-based with a threshold") and would routinely trip a 5%-dropped
gate.
*Fix:* implement a deterministic rule that uses a reference-panel allele frequency (not the study's own EAF alone). Keep a
palindrome if |EAF − 0.5| > τ (τ = 0.08, i.e. MAF < 0.42, configurable and versioned) and EAF agrees with the reference AF
orientation; otherwise route it to review. GWASLab `infer_strand(ref_alt_freq=…, maf_threshold=…)` does this against a VCF with
AF. Record τ and the panel identity in provenance.

**M3. No gate for the fraction of dropped variants.**
`gwas-agentic-ai/src/gwas_agentic_ai/tools/harmonisation/adapter.py:68-81,237` counts included, excluded and review rows but
never escalates. ADR-007 and `GUARDRAILS.md` do not name a threshold.
*Fix:* add `HarmonisationGatePolicyV1(max_excluded_fraction=0.05, max_review_fraction=…)` and emit a
`HumanReviewRequestV1(reason=EXCESSIVE_VARIANT_LOSS)` when a limit is exceeded. See the proposal in `docs/contracts_proposal.md`.

**M4. Build inference samples the first N rows, and the MEDIUM thresholds are below the thesis's 90% target.**
`gwas-build-agent-ready/src/gwas_build_agent/tools/coordinate_inference.py:95-96` streams the first 10,000 usable rows. On a
position-sorted file, that covers only part of chr1. `InferenceConfig` (`:21-25`) sets MEDIUM at a 0.70 match rate with a
0.10 margin. The hub gate proceeds on whatever confidences the caller lists.
*Fix:* use deterministic stratified sampling (per-chromosome quotas, or seeded reservoir sampling with the seed recorded). Set
the review trigger to `max(rate37, rate38) < 0.90`, which matches HIGH. Record both per-build match rates in the provenance
record.

**M5. The scientific test environment is broken, so the Phase 2B harmoniser evidence cannot be reproduced on this machine today.**
The only GWASLab install (`~/.venv`, Python 3.13) fails on import:
`AttributeError: module 'pysam.libcalignedsegment' has no attribute 'CMATCH'`. pysam 0.22.1 is pinned in
`gwas-harmonization-main/pyproject.toml` and predates official cp313 wheels. As a result, all 3 real-reference harmoniser tests
and the hub's real adapter test skip. The hub (`pyproject.toml:12-15`), `gwas-postgwas` and `gwas-orchestrator` have **no lock
file**; the hub pins only ranges.
*Fix:* create one Python 3.11 environment for the harmoniser (pysam 0.22.1 has cp311 wheels). Export `conda-lock` or
`uv pip compile` lock files for every repo. Record the `GWAS_HARMONISER_PYTHON` path in a checked-in `.env.example`.

**M6. The literature agent detects invented citations but does not block them, and the detector is easy to evade.**
`literature-evidence-agent-ollama/src/litagent/llm_reasoning.py:26-39`. `invalid_citations` is only reported; the answer text
containing them is still written to `answer.json` (`runner.py:89`). The regex `PMID:\d+` misses `PMID 123`, `PMID: 123` and
`(Smith 2019)`. The prompt context is truncated at 42k characters (`:19`), so an "allowed" ID may be one the model never saw.
*Fix:* switch to structured output of `{claim, evidence_ids[]}`, validate IDs against the set of IDs *actually included in the
prompt*, and reject (retry once, then fail) on any unknown ID. Normalise every PMID pattern variant. This follows
`EvidenceBundleV1`, where citation validity and support are separate.

**M7. Provenance is anchored to git commits that do not exist.**
`gwas-postgwas` has no commits (unborn branch, everything staged). The build agent has an untracked `hpc_build_runner.py`. The
harmoniser authority lives on a feature branch. `_git_commit()` (`build_resolver/adapter.py:62-75`) returns `None` on failure
without warning, so a manifest can claim reproducibility with no commit behind it.
*Fix:* commit or tag each authority (e.g. `v1.0.0-thesis`). Make the adapters fail, or emit a blocking warning, when
`git_commit is None` or the tree is dirty.

**M8. There is no deterministic sanity check that the "beta" column is not actually an OR (and vice versa).**
`gwas-harmonization-main/src/gwas_pipeline/harmonize.py:199-201` trusts the mapping. The planned LLM column-mapping step will
propose these mappings, so a wrong `beta ← OR` mapping would produce wrong signs everywhere after flipping. That is the
boundary where the core rule matters most.
*Fix:* add deterministic checks on the mapped values:
- For a "beta" column, all values > 0 with a median near 1 means it is likely an OR → STOP or review.
- For an "OR" column, any value ≤ 0 → STOP.
- When both beta and OR are present, check |beta − ln OR| against a declared tolerance.
- When P and SE are present, check the implied |z| = |beta/SE| against the z implied by P.

LLM-proposed mappings must pass these checks before they are accepted.

**M9. Positions are silently rounded.**
`gwas-harmonization-main/src/gwas_pipeline/harmonize.py:168`. *Reproduced:* `200.6 → 201`. The same happens in the build
resolver's `int(float(...))` (`coordinate_inference.py:102`), which truncates instead of rounding.
*Fix:* reject non-integer positions as `invalid_chr_or_pos` with a logged reason, and never round.

### Minor

- **m1.** A hard-coded fallback study accession `"GCST005038"` is passed to GWASLab (`run_canonical_grch37.py:745`), so runs of other studies are mislabelled. Use `study_cfg["study_accession"]` or `"UNSPECIFIED"`.
- **m2.** The harmoniser subprocess call has no timeout (`gwas-agentic-ai/.../harmonisation/adapter.py:197`). Add `timeout=` from the request and map `TimeoutExpired` to a typed error.
- **m3.** SE derived from a CI assumes a 95% interval (`harmonize.py:122`). Require `ci_level` in the study config.
- **m4.** The header detector scans up to 100 lines, including data rows, and returns the first build-like token as "strong" evidence (`tools/header_detector.py:19-40`). Stop at the first non-comment data row.
- **m5.** No prompt-version identity is computed. Hash each prompt template (SHA256) and store it in `ModelIdentityV1.prompt_version` (`contracts/provenance.py:40`) automatically, instead of a hand-written string.
- **m6.** The chromosome normaliser maps `23→X`, `24→Y`, `25→XY` and `26→MT` (`reference/provider.py:31-38`). This follows the PLINK convention, but `25` means PAR in PLINK and `XY` is not a GRCh37 contig in the FASTA. Document it, or route `25` to review.
- **m7.** The legacy runner can still be invoked directly without a `BuildResolutionV1` (acknowledged in `PHASE2B_REPORT.md §15`). Require `--build-resolution-sha256` in `run_canonical_grch37.py` unless an explicit `--unsafe-standalone` flag is given.
- **m8.** Derived GRCh38 liftover output from the harmoniser is coordinate-only (correctly documented). Label the artifact file itself (`*_derived_grch38_coordinates_only.tsv.gz`) so that no downstream step mistakes it for a harmonised GRCh38 file.
- **m9.** Workspace sprawl: at least 12 overlapping GWAS repos. The superseded `gwas_harmonizer_agent` has its own palindromic, flip and build logic (`harmonizer.py`, `inspector.py`), which is a risk of importing the wrong authority. `CLAUDE.md` now names the authorities; consider archiving the rest.

## 4. Deterministic core checklist

| Requirement | Status | Where |
|---|---|---|
| Build via rsID/position vs GRCh37 & GRCh38 with match rate | **Implemented** (per-build rates, margin, evaluable count), but optional and off by default (C2); silent fallthrough (C1); first-N sampling (M4) | `coordinate_inference.py:151-266` |
| Palindromic A/T, C/G, EAF-based with threshold | **Not implemented**: all palindromes excluded to review (M2); possible pre-review flip (M1) | `qc.py:21,87`; runner `:343-385` |
| Allele flip + effect sign flip | **Implemented** via a single GWASLab `flip_allele_stats` after `check_ref`, mapped back by row ID; transformation classified | runner `:764-775`; `gwaslab_bridge.py:111-144` |
| OR ↔ beta | beta = ln(OR) when beta is missing; OR inverted on swap; no OR from beta; no beta/OR consistency check (M8) | `harmonize.py:199-201` |
| −log10 p detection | **Name-based only**, reproduced wrong results (C3) | `harmonize.py:178-184` |
| chr notation normalisation | `chr` prefix stripped; 23/24/26 → X/Y/MT in the resolver; GWASLab `basic_check` in the harmoniser | `harmonize.py:100-101`; `provider.py:23-45` |
| Liftover | GWASLab + UCSC hg19ToHg38 chain; unmapped rows kept with reason `liftover_unmapped` | runner `:834-876` |
| Dropped-variant logging | **Good**: per-row `qc_dropped_reason` and review buckets; the build resolver counts malformed rows | `qc.py:164-225`; runner `:259-420` |

## 5. Test status (run 2026-09-30)

| Suite | Interpreter | Result |
|---|---|---|
| `gwas-agentic-ai` (default env) | miniconda `biomni_e1` Py 3.11.15 | **36 passed, 18 skipped** (build-agent package not on the path) |
| `gwas-agentic-ai` + build agent on `PYTHONPATH` | same | **49 passed, 5 skipped**: 4 coordinate truth cases (no reviewed case config) and 1 real harmoniser adapter (no working GWASLab Python) |
| `gwas-build-agent-ready` | its `.venv` | **47 passed** |
| `gwas-harmonization-main` | `biomni_e1` / `gwas-agent` | **21 passed, 3 skipped** (real reference-bundle tests; the GWASLab env is broken, M5) |
| `gwas-harmonization-main` | `gwas-harmonizer` env | **collection errors** (missing deps) |
| `gwas-postgwas` | its `.venv` | **38 passed** |

Nothing failed. However, **none of the tests that exercise real reference-backed allele correction ran**, so the Phase 2B
artifact-level claims could not be re-verified in this audit.

## 6. Reproducibility

| Item | Status |
|---|---|
| Pinned deps | Harmoniser: exact pins in `pyproject.toml`. Build agent: `environment.yml` + Dockerfile. Hub/post-GWAS/orchestrator: ranges only, no lock files (M5). |
| Reference versions | Good: SHA256 + size registry with dbSNP b157, g1k_v37 and the chain. Not independently curated. No GRCh38 FASTA registered. |
| Random seeds | Deterministic core has no randomness (good). Study agent Ollama `seed=42, temperature=0` (`gwas_study_agent.py:1292-1295`). Literature agent: temperature 0.1, no seed. `BenchmarkResultV1.random_seed` exists. |
| Logging/provenance | Strong in contracts (`ProvenanceLinkV1`, `RunManifestV1`, input-immutability hash check in the build adapter). Gaps: no per-fact provenance record; git commit may be `None` (M7); prompt versions are hand-written (m5). |

## 7. Recommended fix order

1. **C1 + C2** (build gate integrity): small change, highest leverage. Every downstream result depends on the build.
2. **C3 + M9** (p-scale and position): silent value corruption at ingestion.
3. **M5 + M7** (environment + commits): without these, no result is reproducible and the real-reference tests cannot run.
4. **M1 + M2** (palindromes): verify M1 at runtime once M5 is fixed, then implement the EAF rule.
5. **M3 + M8** (drop-fraction gate, effect-type checks): must exist before the LLM column-mapper is introduced.
6. **M6**: before the PubMed agent is integrated.
