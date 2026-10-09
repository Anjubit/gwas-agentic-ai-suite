#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "usage: $0 USER@HPC REMOTE_RUN_DIR LOCAL_RUN_DIR" >&2
  exit 2
fi
HOST="$1"
REMOTE="$2"
LOCAL="$3"
mkdir -p "$LOCAL"

# Include only bounded, report-oriented artifacts. Large *.tsv.gz outputs stay remote by default.
rsync -av --prune-empty-dirs \
  --include='*/' \
  --include='status.json' \
  --include='run_manifest.json' \
  --include='artifacts.json' \
  --include='*.metadata.yaml' \
  --include='*.qc_metrics.json' \
  --include='*.qc_steps.tsv' \
  --include='*.report_stats.json' \
  --include='*.report.html' \
  --include='*.png' \
  --include='*.log' \
  --include='*.stdout.log' \
  --include='*.stderr.log' \
  --exclude='*' \
  "${HOST}:${REMOTE%/}/" "$LOCAL/"
