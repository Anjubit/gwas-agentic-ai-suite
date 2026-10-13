# Getting started

This guide installs everything on macOS or Linux and runs one demo. It assumes basic use
of a terminal. Allow about an hour, most of it for downloading reference files.

## 1. Prerequisites

| Need | Why | How |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | creates each tool's Python environment from its lock file | see the uv website |
| Git | to clone this repository | system package manager |
| PLINK 1.9 | LD clumping in post-GWAS | download PLINK 1.9 for your platform; the validated binary was v1.9.0-b.8 (SHA256 in [REPRODUCIBILITY.md](REPRODUCIBILITY.md)) |
| Ollama + `qwen3:4b` (optional) | only for running the Supervisor with a local model | install Ollama, then `ollama pull qwen3:4b` |
| Reference files | build tables, GRCh37 FASTA, dbSNP, chain files, LD panel, gene intervals | see [REFERENCE_DATA.md](REFERENCE_DATA.md) |
| Howard 2019 extract (optional) | the demo input; not included | see [DATA.md](DATA.md) |

## 2. Tell the suite where things are

```bash
cd gwas-agentic-ai-suite
cp .env.example .env
# edit .env: set GWAS_BUILD_REFERENCE_ROOT, GWAS_HARMONISATION_REFERENCE_ROOT,
# GWAS_POSTGWAS_REFERENCE_ROOT, GWAS_PLINK and (for the demo) GWAS_BUILD_HOWARD_INPUT
source setup_env.sh
```

`setup_env.sh` sets every tool location relative to this folder, reads your `.env`, writes
the harmoniser's local reference bundle from its template, and prints a warning for each
required value that is still missing. Run it in every new terminal (it must be `source`d).

## 3. Create the Python environments

Each tool has its own environment, created from its lock file. Run from the repository root:

```bash
(cd hub        && uv sync --frozen --all-extras --all-groups)   # Python 3.11.15, includes the build agent
(cd harmoniser && uv sync --frozen --all-groups)                # Python 3.11.15
(cd postgwas   && uv sync --frozen --all-extras)                # Python 3.11.15
(cd literature && uv venv --python 3.13.12 .venv \
               && uv pip install --python .venv/bin/python -r requirements.lock.txt)
```

The hub, harmoniser and post-GWAS environments are needed for the demo. The literature
environment must also exist, because the run script checks for it, even though the demo
policy does not call it.

The build resolver also has a standalone environment (Python 3.10.20). Its
`requirements.lock.txt` installs the package from the author's GitHub over SSH, so install
the pinned dependencies and then the local folder instead:

```bash
cd build-resolver
uv venv --python 3.10.20 .venv
grep -v '^-e ' requirements.lock.txt > /tmp/build-resolver-req.txt
uv pip install --python .venv/bin/python -r /tmp/build-resolver-req.txt
uv pip install --python .venv/bin/python --no-deps -e .
```

The hub does not need this environment: in the integrated workflow the build agent runs
inside the hub environment.

## 4. Run the demo

The demo runs the deterministic baseline Supervisor (no language model) on the Howard
extract: build resolution → GRCh37 harmonisation → validation → report.

```bash
source setup_env.sh
cd hub
.venv/bin/python scripts/run_agent.py configs/run_configs/howard2019/howard2019_10k.yaml \
    --provider baseline --run-id howard-demo-1 --results results/agent \
    --policy scripts/benchmark/supervisor_policy_benchmark_bhvr.yaml
```

### Expected output

The script prints a JSON summary like this (paths shortened):

```json
{
  "run_id": "howard-demo-1",
  "status": "COMPLETED",
  "terminal_reason": "WORKFLOW_COMPLETE",
  "paused_for_review": null,
  "provider": "deterministic-baseline",
  "model": null,
  "endpoint": "IN_PROCESS",
  "policy": "phase3-bounded-supervisor-benchmark-bhvr@1.0.0",
  "final_report": "results/agent/howard-demo-1/supervisor/final_report.html",
  "final_report_json": "results/agent/howard-demo-1/supervisor/final_report.json",
  "run_manifest": "results/agent/howard-demo-1/supervisor/run_manifest.json",
  "decision_log": "results/agent/howard-demo-1/supervisor/decisions.jsonl"
}
```

Open `final_report.html` in a browser. The analysis-ready file should match the validated
checksum:

```bash
shasum -a 256 results/agent/howard-demo-1/outputs/002-harmonise-attempt-1/harmonisation/howard-demo-1-canonical-grch37-a1.analysis_ready.tsv.gz
# 423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d
```

Run IDs are never reused: use a new `--run-id` each time. `results/` is ignored by Git.

To let a local model make the decisions instead, start Ollama and use
`--provider ollama --model qwen3:4b` (see `hub/README.md`).

## 5. Tests

```bash
source setup_env.sh
cd hub
PYTHONPATH="$PWD:$PWD/src" .venv/bin/python -m pytest -q -ra
```

With all variables set (references, PLINK, the Howard input and existing tool
environments), the suite run of 2026-10-13 gave **641 passed, 14 skipped, 0 failed**.
Expected skips:

- 4 × `test_tool_pins.py` and 1 × `test_real_grch37_adapter_boundary`: the tool folders
  are not separate Git checkouts, so pinned-commit identity cannot be checked here.
- 4 × reviewed coordinate cases, 1 × finished Howard report run, 1 × live PubMed/Europe PMC,
  1 × live Ollama model, 1 × LD panel and 1 × VEP: optional external prerequisites that
  need explicit opt-in or reviewed configuration.

Without the references or the Howard input, more tests skip; none should fail.

Each tool folder also has its own tests (`cd <folder> && .venv/bin/python -m pytest -q`).

## Troubleshooting

- `REFUSED: <VARIABLE> ...`: a required variable or file is missing; check `.env` and
  re-run `source setup_env.sh`.
- `... is not set; source setup_env.sh at the repository root`: a script needs a path that
  used to be hard-coded; set the named variable.
- The run pauses for human review: this is intended when a gate fails (for example a
  GRCh38 or uncertain build). See `hub/docs/` for the review workflow.
