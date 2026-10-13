Part of gwas-agentic-ai-suite; see root README.

# GWAS Build Agent

A standalone, deterministic and reference-backed tool for resolving the genome assembly used by human GWAS summary-statistics files.

**Version 1.0.0** combines explicit provenance (metadata, header comments,
filename) with optional coordinate concordance against user-supplied GRCh37
and GRCh38 reference mappings. References may be raw local tab-delimited tables
or prebuilt SQLite indexes. It is designed to make a conservative, auditable
decision before coordinate-dependent harmonisation or post-GWAS analysis.

> Important: no software can correctly infer the build for literally every possible GWAS file. This project supports common tabular human SNP-based summary-statistics formats and returns `UNKNOWN` or `AMBIGUOUS` when evidence is insufficient or conflicting instead of guessing.

## Why this exists

A chromosome/base-pair coordinate only has meaning relative to a reference assembly. Confusing GRCh37/hg19 and GRCh38/hg38 can cause incorrect variant lookup, locus definition, gene mapping and harmonisation. GWAS standards therefore treat genome assembly as important metadata, while established tools such as MungeSumstats and GWASLab provide reference-backed build inference when explicit metadata are unavailable.

## What the agent does

```text
GWAS summary statistics
        |
        v
1. Metadata / YAML
        |
2. Header / comments
        |
3. Filename
        |
        +---- confident explicit build? ----> return with provenance
        |
        v
4. Optional reference-backed inference
   - detect rsID / chromosome / position columns
   - sample variants
   - compare to GRCh37 reference provider
   - compare to GRCh38 reference provider
   - calculate concordance and margin
        |
        v
GRCh37 / GRCh38 / OTHER / AMBIGUOUS / UNKNOWN
+ confidence + evidence + warnings + diagnostics
```

The build decision is deterministic. An LLM is not used to guess or override the genome build.

## Main features

- GRCh37/hg19 and GRCh38/hg38 normalization.
- Explicit metadata detection, including `genome_assembly`.
- Header/comment detection.
- Filename detection with deliberately low confidence.
- Safe handling of unsupported explicit builds (`OTHER`).
- Safe `UNKNOWN` and `AMBIGUOUS` outcomes.
- Reference-backed rsID + chromosome + position concordance.
- Coordinate-only fallback when rsIDs are absent, with confidence capped at `MEDIUM`.
- Streaming input; does not load full GWAS files into memory.
- Supports common `.tsv`, `.txt`, `.csv`, whitespace-delimited and gzip/bgz/bz2/xz-compressed files.
- Common column aliases such as `SNP/rsID/variant_id`, `CHR/chromosome`, and `BP/POS/base_pair_location`.
- Direct one-pass streaming of `.tsv`, `.txt`, `.tsv.gz`, `.txt.gz`, and
  gzip-compatible `.bgz` reference mappings.
- Indexed SQLite reference resources remain supported for fast repeated lookups.
- Single-file CLI, recursive folder scan, JSON/TSV/HTML reporting.
- Responsive, fully offline HTML dashboards with escaped file-derived content.
- Metadata sidecar-name sanity checks.
- Reproducible tests and GitHub Actions workflow.
- Dockerfile for a portable runtime.

## Installation

Recommended Python: 3.11 or 3.12.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

Verify:

```bash
gwas-build-agent --version
gwas-build-agent doctor
python -m pytest -q
```

## Quick start: explicit evidence only

```bash
gwas-build-agent detect study-Build37.tsv.gz --json
```

With a GWAS Catalog-style metadata sidecar:

```bash
gwas-build-agent detect study.tsv.gz \
  --metadata study.tsv.gz-meta.yaml \
  --output results/study_run \
  --json
```

The optional `--output` directory creates a reproducible single-run bundle:

```text
results/study_run/
├── result.json
├── run_manifest.json
└── html/
    └── index.html
```

Open the report on macOS with:

```bash
open results/study_run/html/index.html
```

If no reliable evidence exists, the tool returns `UNKNOWN` rather than guessing.

## Reference-backed inference

Reference inference requires **two local reference mappings**, one for GRCh37
and one for GRCh38. Large reference data are intentionally not committed to
Git. Raw tab-delimited tables can be used directly; manual conversion is not
required.

First prepare simple variant-coordinate tables such as:

```text
variant_id    chromosome    position
rs123         1             123456
rs456         2             789012
```

Use raw references directly:

```bash
gwas-build-agent detect mystery_sumstats.tsv.gz \
  --infer-coordinates \
  --grch37-reference refs/grch37_reference.txt.gz \
  --grch38-reference refs/grch38_reference.txt.gz \
  --sample-size 10000 \
  --json
```

Each raw reference is streamed once for a detection run. Only the sampled GWAS
identifiers and matching coordinates are retained in memory.

For faster repeated runs, optionally build SQLite indexes:

```bash
gwas-build-agent build-reference grch37_reference.tsv.gz refs/grch37.sqlite
gwas-build-agent build-reference grch38_reference.tsv.gz refs/grch38.sqlite
```

Then use the indexes with the same detection command:

```bash
gwas-build-agent detect mystery_sumstats.tsv.gz \
  --infer-coordinates \
  --grch37-reference refs/grch37.sqlite \
  --grch38-reference refs/grch38.sqlite \
  --json
```

Cross-check an explicitly declared build:

```bash
gwas-build-agent detect study.tsv.gz \
  --metadata study.tsv.gz-meta.yaml \
  --validate-coordinates \
  --grch37-reference refs/grch37.sqlite \
  --grch38-reference refs/grch38.sqlite \
  --json
```

If strong explicit evidence and reference-backed evidence disagree, the tool returns `AMBIGUOUS` rather than silently choosing one.

## Batch mode

```bash
gwas-build-agent scan /path/to/gwas/files \
  --output results/build_scan
```

With reference inference:

```bash
gwas-build-agent scan /path/to/gwas/files \
  --infer-coordinates \
  --grch37-reference refs/grch37.sqlite \
  --grch38-reference refs/grch38.sqlite \
  --output results/build_scan
```

Outputs:

- `build_detection_results.json`
- `build_detection_results.tsv`
- `build_detection_report.html`

## Example result

```json
{
  "status": "BUILD_INFERRED",
  "genome_build": "GRCh38",
  "confidence": "HIGH",
  "method": "coordinate_concordance",
  "evidence": [
    {
      "source": "reference",
      "field": "coordinate_concordance",
      "normalized_build": "GRCh38",
      "strength": "strong"
    }
  ],
  "warnings": [],
  "diagnostics": {
    "variants_sampled": 10000,
    "variants_evaluable": 9421,
    "grch37_match_rate": 0.071,
    "grch38_match_rate": 0.973,
    "match_rate_margin": 0.902
  }
}
```

## Confidence policy

Defaults are deliberately conservative and configurable in code:

- at least 1,000 reference-evaluable variants;
- `HIGH`: best match rate >= 0.95 and margin >= 0.20 (the other build clearly lower);
- `MEDIUM`: best match rate >= 0.70 and margin >= 0.10;
- lower support or small separation -> `AMBIGUOUS`;
- too few evaluable variants -> `UNKNOWN`;
- coordinate-only inference is capped at `MEDIUM`;
- a metadata, header or filename label is `LOW` with `requires_review: true`
  (`label_only_unvalidated`) until `--validate-coordinates` confirms it; the
  confirmed result takes the coordinate confidence;
- requested validation that returns `UNKNOWN`, `AMBIGUOUS` or `ERROR` leaves the
  label `LOW` and records `coordinate_validation_<status>`; a label that
  disagrees with the coordinates is `AMBIGUOUS` (`label_coordinate_conflict`).

Every result carries `requires_review` and machine-readable `review_reasons`.

These thresholds are engineering defaults, not universal biological constants. They should be benchmarked on the intended data collection before production use.

CLI options include `--sample-size`, `--seed`, `--cache-dir`, `--min-evaluable-variants` (also accepted
as `--min-evaluable`), `--min-match-rate`, and
`--min-match-rate-difference`.

## Supported inputs

The parser is intended for common tabular human SNP summary statistics. It recognizes many common aliases, including:

| Meaning | Examples |
|---|---|
| Variant ID | `SNP`, `rsID`, `variant_id`, `MarkerName` |
| Chromosome | `CHR`, `chrom`, `chromosome` |
| Position | `BP`, `POS`, `position`, `base_pair_location` |
| Effect allele | `A1`, `EA`, `effect_allele` |
| Other allele | `A2`, `NEA`, `other_allele` |

Non-SNP GWAS (for example gene-based or CNV-only studies), exotic binary formats, files without usable coordinates, or datasets with insufficient reference overlap may return `UNKNOWN` and should be handled by a dedicated parser or manual review.

## Repository layout

```text
gwas-build-agent/
├── src/gwas_build_agent/
│   ├── agent/                  # orchestration
│   ├── tools/                  # deterministic evidence + inference tools
│   ├── reference/              # provider resolution, raw tables, SQLite
│   ├── batch.py                # folder scans
│   ├── report.py               # JSON/TSV/HTML reports
│   └── cli.py
├── tests/
├── docs/
├── examples/
├── .github/workflows/
├── Dockerfile
├── pyproject.toml
└── README.md
```

## Scientific positioning

This project does **not** claim to invent genome-build inference. Established tools already address parts of the problem:

- NHGRI-EBI GWAS Catalog / GWAS-SSF: standardized summary-statistics and metadata handling.
- MungeSumstats: reference-backed build inference and summary-statistics munging.
- GWASLab: build inference using reference SNP coordinates plus broad harmonisation/QC functionality.

The focus here is a small standalone **build resolver** that combines declared evidence and reference evidence, exposes confidence/provenance, stops safely on conflicts, and can be inserted as a pre-harmonisation gate in larger GWAS workflows.

## Documentation

- [User guide](docs/USER_GUIDE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Methods](docs/METHODS.md)
- [Reference setup](docs/REFERENCE_SETUP.md)
- [Validation and benchmarking](docs/VALIDATION.md)
- [GitHub release guide](docs/GITHUB_GUIDE.md)
- [Limitations](docs/LIMITATIONS.md)
- [Scientific basis and related tools](docs/SCIENTIFIC_BASIS.md)

## Development and tests

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
```

## License

MIT. See `LICENSE`.

## Status

Research software. It is intended for bioinformatics QC and workflow preflight use, not clinical or diagnostic decision-making.
