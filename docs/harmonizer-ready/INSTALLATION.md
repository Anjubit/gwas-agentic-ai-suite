# Installation

## Prerequisite

You need the collaborator repository containing:

```text
scripts/run_canonical_grch37.py
scripts/generate_report_stats_plots.py
scripts/assemble_html_report.py
src/gwas_pipeline/
configs/
examples/
```

This package is an overlay and refuses to overwrite an existing file with the same overlay filename.

## Install

```bash
./install_into_repo.sh /path/to/gwas-harmonization-main
cd /path/to/gwas-harmonization-main
conda activate gwas-hamonizantion
pip install -e .
pip install -r requirements-harmonizer-ready.txt
```

Verify:

```bash
python --version
python -c "import gwaslab,pandas,yaml,pysam,pyfaidx; print('dependencies OK')"
```
