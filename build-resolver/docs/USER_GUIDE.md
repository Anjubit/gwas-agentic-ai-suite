# Beginner User Guide

This guide starts from opening Terminal and ends with an offline HTML report.
GWAS Build Agent determines whether a GWAS summary-statistics file uses GRCh37
or GRCh38. It reports uncertainty instead of guessing.

## 1. Open Terminal and enter the repository

On macOS, open **Terminal** from Applications → Utilities. Then run:

```bash
cd <REPO_ROOT>/build-resolver
```

## 2. Activate the Python environment

```bash
source .venv/bin/activate
```

Your prompt should now begin with `(.venv)`. Verify the installation:

```bash
gwas-build-agent --version
gwas-build-agent doctor
```

If the command is unavailable, install the local package:

```bash
python -m pip install -e '.[dev]'
```

## 3. Keep data and references outside the source repository

Large GWAS and reference files should not be committed to Git. A simple local
layout is:

```text
~/gwas-build-agent-data/
├── input/
│   ├── study.tsv.gz
│   └── study.tsv.gz-meta.yaml
├── references/
│   ├── grch37_reference.txt.gz
│   └── grch38_reference.txt.gz
└── results/
```

The input may be elsewhere. Supply its full path in each command. Reference
setup and supported table columns are described in `docs/REFERENCE_SETUP.md`.

## 4. Run an explicit metadata test

Use this when a trusted metadata YAML belongs to the summary-statistics file:

```bash
gwas-build-agent detect \
  ~/gwas-build-agent-data/input/study.tsv.gz \
  --metadata ~/gwas-build-agent-data/input/study.tsv.gz-meta.yaml \
  --output ~/gwas-build-agent-data/results/metadata_test \
  --json
```

The program checks metadata before header comments and filename evidence. The
`--output` directory is one analysis run; it does not change the scientific
JSON printed in Terminal.

## 5. Run coordinate inference

Use coordinate inference only when explicit evidence is absent or weak. Both
GRCh37 and GRCh38 references are required:

```bash
gwas-build-agent detect \
  ~/gwas-build-agent-data/input/mystery_study.tsv.gz \
  --infer-coordinates \
  --grch37-reference ~/gwas-build-agent-data/references/grch37_reference.txt.gz \
  --grch38-reference ~/gwas-build-agent-data/references/grch38_reference.txt.gz \
  --sample-size 10000 \
  --output ~/gwas-build-agent-data/results/mystery_study_run \
  --json
```

The references may be `.tsv`, `.txt`, `.tsv.gz`, `.txt.gz`, gzip-compatible
`.bgz`, or package-built SQLite indexes. Raw reference tables are streamed and
are not loaded fully into memory.

## 6. Find the saved results

For the run above, the output is:

```text
~/gwas-build-agent-data/results/mystery_study_run/
├── result.json
├── run_manifest.json
└── html/
    └── index.html
```

- `result.json` is the exact structured scientific result.
- `run_manifest.json` records input paths, references, parameters, version and
  report paths.
- `html/index.html` presents the same result as an offline dashboard.

## 7. Open the HTML report on macOS

```bash
open ~/gwas-build-agent-data/results/mystery_study_run/html/index.html
```

The report uses embedded HTML/CSS only. It does not need internet access and
does not send data to an external service.

## 8. Understand the status

- `BUILD_DETECTED`: the build was found from explicit evidence such as trusted
  metadata, a header, or the filename.
- `BUILD_INFERRED`: the build was inferred deterministically by comparing
  sampled variants with GRCh37 and GRCh38 coordinate references.
- `AMBIGUOUS`: the available evidence cannot safely distinguish the build.
- `UNKNOWN`: there is insufficient evidence, so the program did not guess.
- `ERROR`: an input, reference, configuration, or reading problem prevented a
  valid assessment.

Confidence is separate from status:

- `HIGH`: strong explicit evidence or strong reference concordance.
- `MEDIUM`: useful but more limited coordinate evidence.
- `LOW`: weak or conflicting evidence needing review.
- `NONE`: no safe build call.

Do not continue coordinate-dependent harmonisation for `AMBIGUOUS`, `UNKNOWN`,
or `ERROR` without investigation.

## 9. Scan a folder

For many files:

```bash
gwas-build-agent scan ~/gwas-build-agent-data/input \
  --infer-coordinates \
  --grch37-reference ~/gwas-build-agent-data/references/grch37_reference.txt.gz \
  --grch38-reference ~/gwas-build-agent-data/references/grch38_reference.txt.gz \
  --output ~/gwas-build-agent-data/results/folder_scan
```

Batch mode writes JSON, TSV and an offline summary report named
`build_detection_report.html`.

## 10. Common problems

**The result is UNKNOWN:** supply correctly associated metadata, or enable
reference-backed inference with both reference files.

**Too few variants are evaluable:** the sampled GWAS rsIDs may have limited
overlap with the references. Increase sample size only when scientifically
appropriate or use broader references; do not weaken thresholds merely to
obtain a build call.

**Metadata and coordinates disagree:** investigate whether the metadata belongs
to the selected data file. Do not silently choose one result.

**A reference cannot be loaded:** check the path, compression integrity, table
header and supported format. Raw tables need recognizable variant ID,
chromosome and position columns.

**The report path contains spaces:** quote it, for example:

```bash
open "/path/to/my results/run_name/html/index.html"
```
