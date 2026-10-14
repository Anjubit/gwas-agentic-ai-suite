# Rebuilding the Chapter 4 tables and figures

`make_all.py` regenerates every table (`tables/`), figure (`figures/`, 300 dpi PNG and PDF plus
caption) and `SOURCES.csv` in `results/`. Run against the private records, the output is byte-identical
to the committed files.

**These scripts need the private run outputs**, which are not in this repository: the hub checkout
with tag `v1.0-thesis` and its `results/` run stores (H1/H2, B1, synthetic runs), the post-freeze
checkout (commit `e26d3f8`), the MungeSumstats baseline outputs, and the Howard input extract.
Without them, `make_all.py` lists what is missing and exits with code 3 (code 0 if
`CH4_ALLOW_MISSING=1`). Nothing is overwritten.

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
cp config.example.env config.env      # set CH4_DATA_ROOT (and any per-input overrides)
set -a; . ./config.env; set +a
.venv/bin/python make_all.py          # writes to build_output/ (or CH4_OUT)
```

| Script | Output |
|---|---|
| `scripts/tables.py` | Tables 4.2–4.8 and A4.1 (CSV), plot data for Figures 4.2, 4.5 and 4.7; registers every value with its source |
| `scripts/fig_4_1_build.py` … `fig_4_7_effort.py` | Figures 4.1–4.7 |
| `scripts/fig_4_8_case_a.py` | `fig_4_8_SKIPPED.txt` (no memory time series was recorded) |
| `scripts/write_sources.py` | `SOURCES.csv` |
| `scripts/common.py` | Paths (`CH4_*` variables), source registry, colour-blind-safe palette (Okabe–Ito: purple LLM, blue deterministic, amber review, red stop) |

All inputs are opened read-only; hub records are read with `git show v1.0-thesis:<path>`.
The scripts only count, summarise and plot values already present in validated records; they do
not re-harmonise, re-clump or change thresholds.

Note: `scripts/tables.py` also writes `fig_4_5_postgwas.json` (Howard lead positions) to the
build output. That file is not committed (see `results/README.md`).
