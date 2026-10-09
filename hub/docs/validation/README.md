# Validation records

Committed summaries of validation runs. The generated run data stay local and are not committed: they are
gitignored under `results/` and may contain absolute paths. Each record names the data's location and checksums
instead.

| Record | Date | Kind | Scope |
|---|---|---|---|
| [HOWARD_2019_2026-10-06.md](HOWARD_2019_2026-10-06.md) | 2026-10-06 | Real data (Howard 2019, 10,000 variants, chr1) | Build resolution → gate → GRCh37 harmonisation; no Supervisor/LLM |
| [HOWARD_ACCURACY.md](HOWARD_ACCURACY.md) | 2026-10-06 | Real data, exhaustive (Howard run a, 8,378 H2 rows) | H2 vs input per transformation class, independent GRCh37 FASTA check, quarantined palindromes |
| [LIVE_LLM_QWEN35_2026-10-06.md](LIVE_LLM_QWEN35_2026-10-06.md) | 2026-10-06 | Controlled fixture run with a live local model | OllamaProvider + Supervisor guardrails/provenance; fixture tools, not a scientific result |
| [BENCHMARK_B1.md](BENCHMARK_B1.md) ([HTML view](BENCHMARK_B1.html)) | 2026-10-06 | Supervisor decision benchmark (12 frozen checkpoints, 6 providers × 3 repeats + 1 secondary condition) | Orchestration decisions only, FIXTURE tools; not a scientific result |
| [HOWARD_POSTGWAS_POSITIONAL.md](HOWARD_POSTGWAS_POSITIONAL.md) ([JSON](HOWARD_POSTGWAS_POSITIONAL.json)) | 2026-10-07 | Real data (Howard 2019, 10,000 variants, chr1), live qwen3:4b, PRODUCTION policy | Full Supervisor run; PLINK clumping + POSITIONAL_ONLY gene mapping (VEP NOT_RUN); lead/LD/window/panel checks; lead r2 matrix, LD-merged loci, post-hoc kb-1000 sensitivity |
| [HOWARD_PIPELINE_REPORT.html](HOWARD_PIPELINE_REPORT.html) | 2026-10-07 | Full pipeline report, Howard run b (`scripts/report_pipeline.py`, from SHA256SUMS-verified run files + the LD recheck JSON) | Build, harmonisation, QC plots (λGC), post-GWAS with LD matrix/merged loci, literature, decisions, provenance |
| [RQ1_X37_STUDY_Y_ACCURACY.md](RQ1_X37_STUDY_Y_ACCURACY.md) | 2026-10-08 | Real data, exhaustive (x37_controlled 8,638 + study_y_grch37 8,498 H2 rows) | H2 vs input per transformation class, independent GRCh37 FASTA check (pysam + pure Python), quarantined palindromes |
| [../SYNTHETIC_VALIDATION.md](../SYNTHETIC_VALIDATION.md) | 2026-10 | Synthetic data with planted truth (runs 001–003) | Real build, harmonisation, post-GWAS and evidence adapters on synthetic input |

Corrections to past runs are recorded in the run's own record, with the fixing commit; the run data are never edited.
