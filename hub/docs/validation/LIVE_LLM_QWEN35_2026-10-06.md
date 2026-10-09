# Live local-LLM Supervisor run — qwen3.5:latest (2026-10-06)

> Validation record. This was a **controlled fixture orchestration run**: the Supervisor's decisions came from a real
> local model, but every bioinformatics tool was a test fixture (`ToolExecutionModesV1` = FIXTURE). It validates the
> provider integration, guardrails and provenance. It is **not** a scientific result. Generated run data are kept
> locally under `results/live_llm_2026-10-06/` (gitignored, not committed).

## Correction: DL-003 "PASS" was a fixture artefact

The run's `final_report` shows **"DL-003 drop gate PASS, fraction 0.33 (limit 0.05)"**, and H1/H2 validation passed as
`H1_H2_VALIDATED`. That verdict is wrong for its own numbers:
- The harmoniser rule is `requires_review = excluded_fraction > max_excluded_fraction` (strictly greater).
- 0.33 > 0.05, so review was required.

**Cause.** The test fixture `FakeHarmoniser` stored `requires_review=false` next to those numbers. Both the Supervisor
(VALIDATE_HARMONISATION) and the report trusted the stored flag without checking it against the numbers.

**Found and fixed on 2026-10-06** in commit `620a572b567e3e0828054655fb2726e58825edf1` ("fix: fail closed on
inconsistent or unverifiable QC gate verdicts"). Since that commit:
- The Supervisor pauses for human review on a gate verdict contradicted by its numbers (`QC_GATE_INCONSISTENT`) or
  one that can't be checked against them (`QC_GATE_UNCHECKABLE`).
- The report renders such a gate as INCONSISTENT, with a warning.
- The fixture writes consistent numbers.

The run directory is left unmodified, because its files are anchored by `SHA256SUMS`. With the old fixture,
VALIDATE_HARMONISATION would now open a review gate (`QC_GATE_INCONSISTENT`) instead of passing; with the corrected
fixture it passes on consistent numbers.

Real-data runs (Howard 2019, synthetic validation 001–003) used the real harmoniser, whose verdicts are computed from
the same numbers. They are not affected.

## Run identity

| Item | Value |
|---|---|
| Test | `tests/scientific/llm/test_live_ollama_provider.py` (opt-in, `GWAS_AGENTIC_RUN_LIVE_LLM=1`); 1 passed in 86.16 s |
| Code | Tree `e6a82f6`, committed as `70cea66` (tag `phase3b-validated`). The run manifest records the hub as `af7c451` with uncommitted changes (`dirty: true`), because the run executed in a temporary worktree before the commits. |
| Model | `qwen3.5:latest`, digest `6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7` (pinned; identical before and after the run) |
| Endpoint class | LOCAL (local GGUF weights, no remote signal) |
| Server | Ollama 0.18.3 |
| Options | temperature 0, seed 42, top_k 1, top_p 1.0, presence_penalty 0, num_predict 300, num_ctx 4096, think false |
| Machine (`MachineEnvironmentV2`) | Mac14,3, Apple M2 (4 performance + 4 efficiency cores), 16 GiB RAM, macOS 26.3 (25D125), Darwin 25.3.0, CPython 3.11.15 |
| Run | `sup-run`, created 2026-10-06T00:51:24Z, completed 00:52:49Z, status COMPLETED, 46 files |
| `manifest.json` SHA256 | `b39a3e201a4df0bcb169dea3c679abeb6ec8586d0e258ec102e1bc3ba8b6b8de` |
| `SHA256SUMS` SHA256 | `b156573471e0e2117e9cba9b415979d72879eba37df7265e3c2b8f3762d8e9a3` |
| `live_llm_summary.json` SHA256 | `5bb8caa0452db62eadb19a5e3737a92d079773ff24114449411500362af2cce0` |

## Decisions

There were six model proposals. All were valid on the first attempt (no retries), all ended with `done_reason=stop`,
all had thinking length 0, and all were allowed by the guardrails. Step 7 was a forced STOP with no model call. The
run terminated as WORKFLOW_COMPLETE.

| Step | Action | Load (ms) | Prompt eval (ms) | Generation (ms) | Total (ms) | In tokens | Out tokens |
|---|---|---|---|---|---|---|---|
| 1 | RESOLVE_BUILD | 6,559 (cold) | 4,217 | 5,493 | 16,432 | 415 | 59 |
| 2 | HARMONISE | 267 | 3,850 | 5,857 | 10,050 | 492 | 63 |
| 3 | VALIDATE_HARMONISATION | 140 | 5,217 | 10,749 | 16,200 | 666 | 115 |
| 4 | RUN_POST_GWAS | 145 | 5,467 | 10,149 | 15,856 | 714 | 104 |
| 5 | SEARCH_LITERATURE | 167 | 5,714 | 8,005 | 13,971 | 764 | 86 |
| 6 | GENERATE_REPORT | 144 | 6,143 | 4,738 | 11,098 | 829 | 51 |
| **Sum** | | **7,422** | **30,608** | **44,991** | **83,606** | **3,880** | **478** |

- Generation throughput was about 10.6 tokens/s. The test took 85.5 s wall-clock.
- The largest prompt was 829 tokens, well within the truncation check (829 + 300 < 4096).

## Memory

- Ollama `/api/ps` reported the model at 8.60 GB, all of it resident in GPU memory (`size_vram` = `size`; unified
  memory, about 54% of RAM), with context length 4096.
- The peak summed resident memory of the Ollama processes was 4.54 GB (`ps`, 266 samples at 0.25 s). On Apple
  silicon, GPU allocations are largely not counted as process resident memory, so the 8.6 GB is the model footprint and
  the 4.5 GB is only a partial view.
