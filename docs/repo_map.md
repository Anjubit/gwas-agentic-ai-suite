# Repository Map

## Consolidated release `v0.2-audit-fixes` (2026-09-30)

Every fix branch was merged into `main` with `--no-ff` (full history kept), each suite was rerun on `main`, and `main` was
tagged `v0.2-audit-fixes` (annotated, local only). The hub pins the tool repositories to these commits in
`configs/tool_pins.yaml`; adapters record `tool_pin` (pinned vs observed commit, dirty flag) in their provenance.

| Repository | `main` / tag commit | Suite on `main` |
|---|---|---|
| `gwas-build-agent-ready` | `5863504c8318beefa1f0fc40f4c55302cbc6c236` (v1.3.0) | 72 passed |
| `gwas-harmonization-main` | `87bac75e07fb05816716191a5e09b18e98a67602` | 79 passed |
| `gwas-postgwas` | `5a1ff0fea90fc3d257e0f6f6e2f7595897b200a1` | 38 passed |
| `literature-evidence-agent-ollama` | `84899f04bc002b4daf45d1afc4e03d2624725128` | 19 passed |
| `GWASAgent` | `df3140c396e8dfcd620ec8e25ff355d5417bbd30` (no fixes; tag on `refactor/modular-langgraph-workflow`) | not rerun (unchanged) |
| `gwas-agentic-ai` (this repository) | tag `v0.2-audit-fixes` on `main` | see the tag commit message |

The harmoniser's `main` now also contains the Phase 2B commit `80e3135` (previously only on
`phase2b/harmonisation-correction`).

# Audit baseline

Tag `audit-baseline-2026-09-30` (annotated, local only; never pushed) marks the state audited in `docs/audit_report.md`.

| Repository (`<HOME>/…`) | Role | Branch at tag | Commit at tag |
|---|---|---|---|
| `gwas-agentic-ai` | Integration hub (contracts, gates, adapters) | `main` | `80a71b6d6d2980c9ea2c0cda288f79e90c3ce50b` |
| `gwas-build-agent-ready` | Build resolver (authority) | `main` | `62663781731d12e7cecbdeed4186469b773a128f` |
| `gwas-harmonization-main` | Harmoniser (authority) | `phase2b/harmonisation-correction` | `80e31356c4813c1ac33cafa395a8a3388bb54607` |
| `gwas-postgwas` | Post-GWAS (authority) | `main` (initial commit) | `f7f707422bf78618b9a0aea5a0baee480762af19` |
| `GWASAgent` | Study-selection / evidence agents | `refactor/modular-langgraph-workflow` | `df3140c396e8dfcd620ec8e25ff355d5417bbd30` |
| `literature-evidence-agent-ollama` | Literature retrieval (prototype) | `main` (new repo) | `d6e61da5b64a6506dc7e40811e4f4ae734737117` |
| `GWASAgent/gwas-coscientist-integrated` | Co-scientist control plane (nested repo, not tagged) | — | `33a94f24ce89cc9db4242d0c07523d9d2ddb72b6` |

Baseline notes:
- `GWASAgent`: the nested `gwas-coscientist-integrated/` repo and the `.matplotlib/` font cache are excluded through `.git/info/exclude` (local-only), not committed.
- `literature-evidence-agent-ollama`: initialised with a `.gitignore` that excludes `.venv/` and caches; `outputs/` run artifacts are committed.
- `gwas-build-agent-ready/hpc_build_runner.py` contains an internal HPC hostname and local paths. Review it before any push to the GitHub remote.

## Fix branches

All branches are local; nothing is pushed. Each fix branch stacks on the previous one in the same repo.

| Audit ID | Repository | Branch | Commits |
|---|---|---|---|
| M5 | `gwas-agentic-ai` | `chore/reproducible-env` | `0e4621e` (uv lock, build-agent path source), `122958b` (venv interpreter symlink) |
| M5, M1 | `gwas-harmonization-main` | `chore/reproducible-env` | `db4879f` (uv lock), `8f58071` (palindrome characterisation, strict xfail) |
| M5 | `gwas-postgwas` | `chore/reproducible-env` | `2e7543f` (uv lock) |
| C1, C2, M4 | `gwas-build-agent-ready` | `fix/build-confidence` | `7db5375` (v1.1.0) |
| C2, C1, M7 | `gwas-agentic-ai` | `fix/build-confidence` | `fd60bf4` (truth set v2, policy), `7ca7502` (dirty-state test), `9f2343d` (gate, defaults, reference registry) |
| C3, M9 | `gwas-harmonization-main` | `fix/pvalue-scale` | `5ef8656` |
| C3 | `gwas-agentic-ai` | `fix/pvalue-scale` | `d65ea2e`, `e5e8796` (DL-002) |
| M2 | `gwas-harmonization-main` | `feat/eaf-rule-flag` | `470c676` (run flag) |
| M2 | `gwas-agentic-ai` | `feat/af-registry` | `d10c7a1` (AF registry, run flag) |
| M4 | `gwas-build-agent-ready` | `perf/position-index` | `f4092f4` (v1.3.0) |
| M4 | `gwas-agentic-ai` | `perf/position-index` | `52fb770` |
| — | `gwas-agentic-ai` | `chore/pin-tools` | tool pins |
| C3 (DL-002) | `gwas-harmonization-main` | `fix/pvalue-scale` | `11ddb06` |
| M1, M2 | `gwas-harmonization-main` | `fix/palindromes` | `9eeef57` |
| M3 | `gwas-harmonization-main` | `fix/drop-gate` | `43bf21c`, `ede0af1` (M1 dtype follow-up) |
| M3 | `gwas-agentic-ai` | `fix/drop-gate` | `e4168ca` (DL-003) |
| M6 | `literature-evidence-agent-ollama` | `fix/pmid-grounding` | `62dab38` |
| M4 | `gwas-build-agent-ready` | `perf/seeded-sampling` | `a8fc43a` (v1.2.0) |
| M4 | `gwas-agentic-ai` | `perf/seeded-sampling` | `021f4d7` |

Other tags: `truth-set-v1` (hub, at `122958b`) preserves the Phase 2A build truth set.
