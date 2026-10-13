# ----------------------------------------------------------------------------
# What:    Build the post-GWAS gene-interval table from an Ensembl GTF.
# Inputs:  GTF.gz path, output TSV path
# Outputs: gene-interval TSV and <out>.report.json beside it
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Build the gene-interval table from an Ensembl GTF (deterministic; writes <out>.report.json beside it).

Usage:  .venv/bin/python scripts/reference_data/build_gene_reference.py GTF.gz OUT.tsv
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from gwas_agentic_ai.tools.postgwas.gene_reference import write_gene_reference

if __name__ == "__main__":
    gtf, out = Path(sys.argv[1]), Path(sys.argv[2])
    report = write_gene_reference(gtf, out)
    Path(f"{out}.report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in {"by_biotype"}}, indent=2, sort_keys=True))
