# Reproducibility

This page records exactly which code is in this repository, how each environment is
pinned, which tools and references were used, and how to check that a run reproduces the
validated output. Version facts are taken from `hub/docs/REPRODUCIBILITY.md` and each
tool's own `docs/REPRODUCIBILITY.md`.

## Source of each folder

Each tool folder was imported with `git subtree add --squash` from a filtered copy of the
source repository's `v1.0-thesis` tag. The source repositories and tags were not changed.

| Folder | Source repository | `v1.0-thesis` commit | Validated scientific commit |
|---|---|---|---|
| `hub/` | `gwas-agentic-ai` | `117be9785afdd4019e89cf12a8d0713f8664f4f5` | (hub freeze) |
| `build-resolver/` | `gwas-build-agent-ready` | `53e08ac80bb5719e570727916e87ffa358c70a49` | `81e92248b639cdcc831ea0a2236f185deb1e6635` |
| `harmoniser/` | `gwas-harmonization-main` | `b6c84756aaae6d37afadaa6819a14b081881eb1a` | `a5a6071fc843326473cc1ceecb665cc556e6a409` |
| `postgwas/` | `gwas-postgwas` | `5db7bb34e8118f9db7601ec8d4e131e0294ffa0c` | `ba98efcb476672ea6d160a877ffb3bd77e418a57` |
| `literature/` | `literature-evidence-agent-ollama` | `68f0cc2856e08075306238d07b2dc0f1bc6b7731` | `84899f04bc002b4daf45d1afc4e03d2624725128` |
| `baselines/mungesumstats/` | copied from the hub tree above (`~/gwas-agentic-ai-mss` is a worktree of the hub) | `117be9785afdd4019e89cf12a8d0713f8664f4f5` | — |

According to `hub/docs/REPRODUCIBILITY.md`, each `v1.0-thesis` commit differs from its
validated scientific commit only in reproducibility documentation and, for the build and
literature repositories, `requirements.lock.txt`.

Because the tools are folders here rather than separate Git checkouts, the hub's runtime
tool-pin check records the suite commit and reports `matches_pin: false`. This is expected;
the table above is the authoritative mapping.

## Changes made while assembling the suite

No scientific logic, threshold or parameter was changed. The only edits replace absolute
local paths with environment variables or placeholders (code fails with an error naming
the missing variable), plus the items listed after the per-file table. Line numbers refer
to the files at the source `v1.0-thesis` tag; "(ins)" marks inserted lines.

### hub
Excluded (not imported): benchmarks/truth_sets/build_real/study_y_author_chr1_10000.tsv, docs/validation/HOWARD_PIPELINE_REPORT.html, docs/validation/HOWARD_POSTGWAS_POSITIONAL.json, docs/validation/HOWARD_POSTGWAS_POSITIONAL.md, results/  [19 files]
Edited (path strings only; lines refer to the v1.0-thesis original):
  CLAUDE.md: 27, 53-56
  PHASE1_REPORT.md: 7, 68
  PHASE2A_REPORT.md: 29, 118
  PHASE2C_REPORT.md: 79
  PHASE2D_REPORT.md: 12-15
  README.md: 15-20
  configs/build_references.yaml: 10
  docs/EVIDENCE_ADAPTER.md: 30
  docs/HARMONISATION_ADAPTER.md: 5
  docs/HARMONISATION_DATAFLOW.md: 5
  docs/POSTGWAS_DATAFLOW.md: 5
  docs/adr/ADR-003-genome-build-resolver-authority.md: 4
  docs/audit_report.md: 7, 21
  docs/repo_map.md: 25
  scripts/baselines/compare_mungesumstats_howard.py: 11(ins), 298(ins), 301-302, 304(ins)
  scripts/baselines/run_mungesumstats_howard.R: 4
  scripts/baselines/run_mungesumstats_howard_c.R: 3
  tests/integration/postgwas/test_adapter.py: 4(ins), 21
  tests/integration/postgwas/test_positional_only.py: 6(ins), 16

### build-resolver
Edited (path strings only; lines refer to the v1.0-thesis original):
  docs/USER_GUIDE.md: 12
  docs/VALIDATION.md: 124, 135, 145-146, 148-149
  hpc_build_runner.py: 9, 11, 13-14

### harmoniser
Excluded (not imported): reference_bundles/reference-bundle.anju.yaml  [1 files]
Added: reference_bundles/reference-bundle.anju.template.yaml
Edited (path strings only; lines refer to the v1.0-thesis original):
  docs/HISTORY.md: 49, 200, 215, 295, 305
  docs/SKILL.md: 680, 686
  docs/VALIDATION.md: 45, 47, 52, 121, 140, 143, 148, 213, 218, 263, 337-338, 348, 439-441, 554-555, 558, 716-717, 720, 823-824, 1011, 1036-1037, 1040, 1088, 1105-1106, 1108, 1153, 1168, 1197, 1252, 1274, 1402, 1465
  scripts/run_canonical_grch37.py: 5(ins), 15-27, 717(ins)

### postgwas
Excluded (not imported): results/  [6 files]
Edited (path strings only; lines refer to the v1.0-thesis original):

### literature
Excluded (not imported): outputs/  [28 files]
Edited (path strings only; lines refer to the v1.0-thesis original):
  requirements.lock.txt: 9

### Later suite commits

- `hub/pyproject.toml:30`, `hub/uv.lock:46,56`: editable build-agent source
  `../gwas-build-agent-ready` → `../build-resolver`.
- `hub/configs/tool_pins.yaml:4,8,13,17,21`: tool repository paths → `../build-resolver`,
  `../harmoniser`, `../postgwas`, `../literature` (tags and commits unchanged).
- `harmoniser/.gitignore` (appended): ignore the bundle rendered by `setup_env.sh`.
- First line of each tool README: "Part of gwas-agentic-ai-suite; see root README."
- Explanatory comments and docstrings only (verified by AST comparison): see the commit
  "Add explanatory headers and SCRIPTS.md" and [SCRIPTS.md](SCRIPTS.md).

Placeholders used in documentation: `<REPO_ROOT>` (this folder), `<HOME>`,
`${GWAS_BUILD_REFERENCE_ROOT}`, `${GWAS_HARMONISATION_REFERENCE_ROOT}`,
`${GWAS_BUILD_HOWARD_INPUT}`, `<VALIDATION_DATA_DIR>`, `<COLLABORATOR_LEGACY_ROOT>` and
similar names for machine-specific locations outside the repository.

## Python environments and lock files

| Folder | Python | Lock file | Lock SHA256 (as committed here) | Install |
|---|---|---|---|---|
| `hub/` | CPython 3.11.15 | `uv.lock` | `2d64d343edf38ca82778341e90dc9e9f826813cfb70caf9facccfc24d68919f6` (tag: `f42607dc…5c85`; differs only in the build-agent path) | `uv sync --frozen --all-extras --all-groups` |
| `harmoniser/` | CPython 3.11.15 | `uv.lock` | `6b49b10fe136a91498245616bfbb240e7bb41618cf435de08201b63db57f1281` (unchanged) | `uv sync --frozen --all-groups` |
| `postgwas/` | CPython 3.11.15 | `uv.lock` | `01be4176da88bc884f40ffa4fd8215ff5887a7827ab77ac5b690ed461f4f6306` (unchanged) | `uv sync --frozen --all-extras` |
| `build-resolver/` | CPython 3.10.20 | `requirements.lock.txt` (pip freeze) | `b1ec6fbc6be22d511cbf76b3d4ff5e39b787942694df5ebe3fb7c2f59ab131d0` (unchanged) | see [GETTING_STARTED](GETTING_STARTED.md) |
| `literature/` | CPython 3.13.12 | `requirements.lock.txt` (pip freeze) | `9fb8f04bb3933dc4876272bbec35c35fe6fc4b78cebd84fe09c9e13d0bfa28dc` (tag: `f4c506e0…c73ee`; editable line changed to `-e .`) | `pip install -r requirements.lock.txt` |

**Suite test run of 2026-10-13.** The hub, harmoniser and post-GWAS environments were
created from their `uv.lock` files. The literature environment could not be built in that
session (package downloads were blocked), so `GWAS_LITERATURE_PYTHON` pointed to the existing
environment of the source `literature-evidence-agent-ollama` checkout at its `v1.0-thesis`
commit `68f0cc2` (clean working tree). The literature tool is not executed by the
benchmark-policy Howard run or by the tests that passed; `run_agent.py` only requires the
interpreter to exist. The build-resolver standalone environment was not created for the
same reason; it is not used by the hub.

In the validated integrated workflow, build resolution ran inside the hub's environment
(the hub `uv.lock` pins the build-agent package), not in the build-resolver's standalone
environment.

### R environment (MungeSumstats baseline)

R 4.3.2, Bioconductor 3.18, MungeSumstats 1.10.1, `BSgenome.Hsapiens.1000genomes.hs37d5`
0.99.1, `SNPlocs.Hsapiens.dbSNP155.GRCh37` 0.99.24. Exact package versions:
`baselines/mungesumstats/docs/validation/mungesumstats-r-packages.lock.tsv`, SHA256
`29dc4c56179d012135072fb9f2a967c4ec355e97e9b5225bb157bee8a4e746b0`.

## External tools and model

| Item | Version | Identity |
|---|---|---|
| PLINK | v1.9.0-b.8 64-bit (22 Oct 2024) | binary SHA256 `8c0b2c211517194932614ba58fb5a9b05dd4f1d600d0a0d7d2ac38646aceea17` |
| Ollama | 0.18.3 | — |
| qwen3:4b | — | digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |

Reference files, versions and checksums: [REFERENCE_DATA.md](REFERENCE_DATA.md).

## H2 checksum check

The analysis-ready Howard output (H2) is byte-reproducible. The validated value is

```text
423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d
```

(recorded in `hub/docs/REPRODUCIBILITY.md`, `hub/docs/validation/HOWARD_ACCURACY.md` and
`hub/docs/validation/MUNGESUMSTATS_COMPARISON.md`). To check it:

```bash
source setup_env.sh                       # needs GWAS_BUILD_HOWARD_INPUT and the references
cd hub
.venv/bin/python scripts/run_agent.py configs/run_configs/howard2019/howard2019_10k.yaml \
    --provider baseline --run-id howard-h2-check-1 --results results/agent \
    --policy scripts/benchmark/supervisor_policy_benchmark_bhvr.yaml
shasum -a 256 results/agent/howard-h2-check-1/outputs/*-harmonise-attempt-*/harmonisation/*.analysis_ready.tsv.gz
```

The run prints `"status": "COMPLETED"` and `"terminal_reason": "WORKFLOW_COMPLETE"`. The H2
file is `<results>/<run-id>/outputs/002-harmonise-attempt-1/harmonisation/<run-id>-canonical-grch37-a1.analysis_ready.tsv.gz`.
The literature tool is not run under this policy, but `run_agent.py` still requires
`GWAS_LITERATURE_PYTHON` to point to an existing interpreter.
The input must be the Howard extract with SHA256 `ae0e96fa…6ad2` (see [DATA.md](DATA.md)).
Run IDs are never reused, so pick a new `--run-id` for each run.
