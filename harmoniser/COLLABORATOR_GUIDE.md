# Collaborator Guide

This guide describes the recommended setup for sharing and jointly developing the GWAS Harmonization project.

## 1. Create The Git Repo

Create a private repository on GitHub, GitLab, or your institutional Git service.

From this folder:

```bash
git init
git add .
git commit -m "Initial GWAS harmonization handoff"
git branch -M main
git remote add origin git@github.com:<org-or-user>/gwas-harmonization.git
git push -u origin main
```

Invite the collaborator with write access or ask them to work through pull requests.

## 2. Install Locally

Use Python 3.12 if possible.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .
```

If `python3.12` is unavailable, use Python 3.11+ and record the exact version in validation notes.

## 3. Configure References

Do not edit the committed template directly for personal absolute paths. Instead:

```bash
cp reference_bundles/reference-bundle.local.yaml reference_bundles/reference-bundle.<yourname>.yaml
```

Then update paths to the shared Drive/HPC/reference location.

## 4. Run Readiness

```bash
python scripts/readiness_check.py \
  --reference-bundle reference_bundles/reference-bundle.<yourname>.yaml \
  --output-dir /path/to/test-output
```

Readiness should pass before any real run.

## 5. Run A Small Validation First

Use the small dbSNP backfill example before running real data:

```bash
PYTHONPATH=src python scripts/run_canonical_grch37.py \
  --input examples/gwas_dbsnp_backfill_focus.tsv \
  --mapping configs/validation/local_glaucoma_mtag_mapping.yaml \
  --study-config configs/validation/local_glaucoma_mtag_study.runtime.yaml \
  --qc-profile configs/default_qc_profile.yaml \
  --reference-bundle reference_bundles/reference-bundle.<yourname>.yaml \
  --legacy-root src \
  --outdir /path/to/test-output \
  --output-prefix dbsnp-backfill-focus-canonical-grch37
```

## 6. Development Workflow

- Keep `main` stable.
- Use feature branches.
- Review pull requests before merging.
- Record meaningful changes in `docs/HISTORY.md`.
- Record validation evidence in `docs/VALIDATION.md`.
- Tag stable versions, e.g. `v0.1.0-t2`, `v0.2.0-hpc`.

## 7. MCP/PBS Direction

Keep harmonization logic in this Python package. Build MCP tools as a controlled interface around the package:

- inspect reference bundles
- run readiness
- stage inputs
- generate PBS scripts
- submit jobs
- check status
- retrieve logs
- sync outputs
- summarize artifact roots

The MCP layer should call package/CLI entry points rather than duplicating scientific logic.
