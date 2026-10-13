#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Pre-flight check: build resolution for the runner plus reference-bundle readiness.
# Inputs:  --input, --study-config, --reference-bundle, --output-dir, optional --controlled-validation-assume-grch37, --json-out
# Outputs: readiness report on stdout and optionally at --json-out
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gwas_pipeline.build_resolution import resolve_for_current_runner
from gwas_pipeline.readiness_profiles import check_readiness


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--study-config", required=True)
    ap.add_argument("--reference-bundle", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--controlled-validation-assume-grch37", action="store_true")
    ap.add_argument("--json-out")
    args = ap.parse_args()

    build = resolve_for_current_runner(
        args.input, args.study_config, args.controlled_validation_assume_grch37
    )
    readiness = check_readiness(
        args.reference_bundle, args.output_dir, "canonical-grch37-derived-grch38"
    )
    ready = bool(build.get("runner_supported")) and readiness["ready"]
    report = {"ready": ready, "build_resolution": build, "readiness": readiness}
    text = json.dumps(report, indent=2, sort_keys=True)
    print(text)
    if args.json_out:
        Path(args.json_out).write_text(text + "\n", encoding="utf-8")
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
