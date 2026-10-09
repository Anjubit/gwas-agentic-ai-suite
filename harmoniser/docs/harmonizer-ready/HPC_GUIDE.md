# HPC / PBS Guide

## Recommended architecture

```text
Mac: user/agent + run registry
       |
       | SSH / bounded commands
       v
HPC: PBS wrapper -> existing deterministic harmonizer -> reports
       |
       v
small summaries/reports copied back to Mac
```

No LLM or agent is required on the HPC.

## 1. Put large files on HPC

Store the real GWAS and references on institutional storage, not in Git.

## 2. Install the collaborator repo + overlay on HPC

Use the same package version and pinned environment as local validation.

## 3. Submit on HPC

From the repository root on the HPC:

```bash
PYTHONPATH=src python scripts/submit_harmonization_pbs.py \
  --input /hpc/path/input.tsv.gz \
  --mapping configs/validation/local_glaucoma_mtag_mapping.yaml \
  --study-config configs/validation/local_glaucoma_mtag_study.runtime.yaml \
  --qc-profile configs/default_qc_profile.yaml \
  --reference-bundle /hpc/path/reference-bundle.yaml \
  --run-root /hpc/path/gwas-runs \
  --output-prefix glaucoma-real \
  --ncpus 8 \
  --memory 32gb \
  --walltime 08:00:00
```

The submitter creates a frozen job specification and calls a fixed PBS template. It does not accept arbitrary shell commands.

## 4. Monitor

Use your site's PBS commands, typically:

```bash
qstat -u "$USER"
```

The run folder also contains `status.json`.

## 5. Pull only small artifacts to Mac

From the Mac:

```bash
scripts/pull_hpc_results.sh \
  user@hpc-host \
  /hpc/path/gwas-runs/<run_id> \
  ~/gwas-harmonization-runs/<run_id>
```

The transfer script includes status, manifests, QC metrics, metadata, logs, review summaries, plots and HTML. Large full GWAS outputs remain remote by default.

## Resource starting points

These are benchmarking starting points, not guaranteed requirements:

- 10k variants: local or small HPC job
- 100k: local may work; HPC preferred for reproducibility
- ~1M: benchmark HPC around 32–64 GB
- ~10M: high-memory HPC or later deterministic chromosome partitioning
