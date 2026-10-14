# Recorded test results

Counts copied from the records named in each row; no tests were re-run to write this file.

| Test run | Date | Result | Record |
|---|---|---|---|
| Hub suite, thesis-freeze release verification (run `thesis-freeze-qwen3-4b-20261008`) | 2026-10-08 | 619 passed, 36 explicitly skipped, 0 failed (160.09 s) | `gwas-agentic-ai@v1.0-thesis:docs/REPRODUCIBILITY.md`, "Release verification passed" list |
| This suite, hub tests with all variables set | 2026-10-13 | 641 passed, 14 skipped, 0 failed | `docs/GETTING_STARTED.md` §5 (commit c49cb96), which also lists the expected skips |
| Live local-LLM end-to-end test (Ollama 0.18.3, `qwen3.5:latest`; workflow `COMPLETED` / `WORKFLOW_COMPLETE`) | 2026-10-06 | 1 passed (86.16 s) | `gwas-agentic-ai/results/live_llm_2026-10-06/pytest_output.txt` and `live_llm_summary.json` (private run store) |

Passing tests show that the code does what the tests check; they are not evidence of scientific
correctness (thesis Section 3.11). The scientific checks are the validation records in
`results/validation/`.
