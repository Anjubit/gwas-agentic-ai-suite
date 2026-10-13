#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Reference-bundle readiness check for one named profile.
# Inputs:  --reference-bundle, --output-dir, optional --profile and --json-out
# Outputs: readiness report on stdout and optionally at --json-out
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gwas_pipeline.readiness_profiles import check_readiness, dump_report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="canonical-grch37-derived-grch38",
                    choices=["canonical-grch37-derived-grch38", "full-two-build-reference"])
    ap.add_argument("--reference-bundle", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--json-out")
    args = ap.parse_args()
    try:
        report = check_readiness(args.reference_bundle, args.output_dir, args.profile)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    text = dump_report(report)
    print(text)
    if args.json_out:
        Path(args.json_out).write_text(text + "\n", encoding="utf-8")
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
