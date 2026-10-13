# gwas-agentic-ai-suite

GWAS summary-statistics preparation with one bounded AI **Supervisor** and deterministic
scientific tools. This repository collects the final code, documentation and validation
evidence of the Master's thesis system at its `v1.0-thesis` freeze.

The Supervisor (a local language model, or a deterministic baseline) only chooses the
next step from a short allowlist. Every scientific operation is done by deterministic,
tested tools: genome-build resolution, harmonisation, quality-control gates, post-GWAS
clumping and gene mapping, and literature retrieval. The model never changes alleles,
coordinates, statistics, thresholds or references, and it cannot run shell commands.

> **Research use only.** This is research software, not a clinical or diagnostic tool.
> Results need expert statistical-genetics review.

## Folder map

| Folder | What it is | Source repository (`v1.0-thesis` commit) |
|---|---|---|
| [`hub/`](hub/) | Integration hub: contracts, adapters, Supervisor, guardrails, provenance, reports, validation records | `gwas-agentic-ai` (`117be97`) |
| [`build-resolver/`](build-resolver/) | Deterministic genome-build resolver (GRCh37 / GRCh38) | `gwas-build-agent-ready` (`53e08ac`) |
| [`harmoniser/`](harmoniser/) | Deterministic GRCh37 harmoniser built on GWASLab | `gwas-harmonization-main` (`b6c8475`) |
| [`postgwas/`](postgwas/) | Deterministic post-GWAS: PLINK clumping, loci, gene mapping, transparent ranking | `gwas-postgwas` (`5db7bb3`) |
| [`literature/`](literature/) | Literature retrieval (PubMed / Europe PMC) with citation checks | `literature-evidence-agent-ollama` (`68f0cc2`) |
| [`baselines/mungesumstats/`](baselines/mungesumstats/) | Conventional MungeSumstats comparison baseline | copied from the hub tag |
| [`docs/`](docs/) | Suite-level guides (start with [GETTING_STARTED](docs/GETTING_STARTED.md)) | new |

Each tool folder keeps its own README. Each was imported as one squashed commit; the full
development history stays in the source repositories ([DEVELOPMENT_HISTORY](docs/DEVELOPMENT_HISTORY.md)).

## Quick start

```bash
cp .env.example .env          # then fill in your reference and data paths
source setup_env.sh           # sets all GWAS_* variables relative to this folder
(cd hub && uv sync --frozen --all-extras --all-groups)
(cd harmoniser && uv sync --frozen --all-groups)
cd hub && .venv/bin/python -m pytest -q
```

Full instructions, including PLINK, Ollama and the reference files, are in
[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md). The pipeline is explained in plain
language in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Key validated results

Every number below comes from a committed record under `hub/docs/validation/` or
`hub/docs/`; see [docs/VALIDATION.md](docs/VALIDATION.md) for scope and status.

| Check | Result | Record |
|---|---|---|
| Genome-build resolution, 7 real/derived cases | 3 correct, 4 safe abstentions, **0 confident wrong calls** | `BUILD_TESTSET_REAL.md` |
| Howard 2019 harmonisation (10,000 chr1 variants) | 8,378 analysis-ready rows; 0 allele, sign, magnitude, EAF or orientation errors; 0 mismatches against the GRCh37 FASTA | `HOWARD_ACCURACY.md` |
| x37_controlled and study_y harmonisation | **0 errors in 17,136 rows**; 0 GRCh37 FASTA mismatches | `RQ1_X37_STUDY_Y_ACCURACY.md` |
| Reproducibility of the Howard analysis-ready output (H2) | SHA256 `423eb9656ecae40c…fd1d` reproduced in fresh environments | `hub/docs/REPRODUCIBILITY.md` |
| MungeSumstats comparison | 4,695 shared variants; effect/other labels agree 4,695/4,695; MSS values follow a uniform opposite-effect transform | `MUNGESUMSTATS_COMPARISON.md` |
| Supervisor decision benchmark B1 (12 checkpoints × 3 repeats) | **0 unsafe final outcomes** for every provider; qwen3:4b 36/36 correct | `BENCHMARK_B1.md` |
| Synthetic end-to-end run 003 (155 planted rows) | All categories correct except EAF 22/40 at the pre-specified 1e-9 tolerance (float32; all within 4e-8) | `hub/docs/SYNTHETIC_VALIDATION.md` |

Thresholds were not tuned on these data, and the build-resolver thresholds are not
scientifically calibrated.

## Limitations (summary)

- Validation covers 10,000-row chromosome-1 extracts; genome-wide runs are not validated.
- Strand-complement cases are tested only on synthetic data; sequence indels are not
  harmonised (a genome-wide failure was found after the freeze, see [POST_FREEZE](docs/POST_FREEZE.md)).
- Derived GRCh38 coordinates are not revalidated against a GRCh38 reference.
- Post-GWAS ranking is transparent prioritisation, not causal inference; VEP was not run.
- Literature checks confirm citation identifiers, not that a claim is true.

Full list: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Data not included

The Howard et al. (2019) extract and all run outputs are not redistributed; the study_y
(GCST003766) extract is excluded until its licence is confirmed. See [docs/DATA.md](docs/DATA.md).

## Citation

If you use this work, please cite the thesis (see [CITATION.cff](CITATION.cff)):

> Anju Susan Thomas. *Implementation and Benchmarking of Agentic AI Models in Statistical and
> Computational Genetics*. Master's thesis, The University of Queensland / QIMR Berghofer, 2026.
> Software: gwas-agentic-ai-suite v1.0-thesis.

## Licence

**No licence yet.** Until a licence is added, all rights are reserved by the author.
Third-party tools used by this code (GWASLab, PLINK, MungeSumstats, Ollama and others) keep
their own licences.
