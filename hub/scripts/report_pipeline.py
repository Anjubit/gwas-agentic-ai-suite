#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Render the full pipeline HTML report for a finished run (read-only on the run).
# Inputs:  run directory; --html path; optional --json, --ld-recheck JSON, --generated-at
# Outputs: HTML report (and optional JSON) at the given paths
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Render the full pipeline HTML report for a finalised run (post-run; the run directory is not modified).

Usage:
  .venv/bin/python scripts/report_pipeline.py <run_dir> --html <out.html> [--json <out.json>]
      [--ld-recheck <postgwas_positional_validation.json>] [--generated-at <ISO-8601 UTC>]

Every run file read must match the run's SHA256SUMS; external inputs (gene reference, LD recheck) are verified by
SHA256 and bound to the run. The output must lie outside the run directory. Two renders of the same inputs differ
only in the generation timestamp.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gwas_agentic_ai.reporting.pipeline_report import PipelineReportError, build_pipeline_report  # noqa: E402
from gwas_agentic_ai.reporting.pipeline_report_html import render_pipeline_html  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--ld-recheck", type=Path)
    parser.add_argument("--generated-at", type=datetime.fromisoformat, default=None)
    args = parser.parse_args(argv)
    run_dir = args.run_dir.resolve()
    for out in (args.html, args.json):
        if out is not None and out.resolve().is_relative_to(run_dir):
            parser.error(f"{out} is inside the run directory, which is immutable")
    generated_at = args.generated_at or datetime.now(UTC).replace(microsecond=0)
    try:
        report, figures = build_pipeline_report(run_dir, generated_at=generated_at, ld_recheck=args.ld_recheck)
    except PipelineReportError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    args.html.write_text(render_pipeline_html(report, figures), encoding="utf-8")
    if args.json is not None:
        args.json.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(f"{args.html} ({report.run_id}, generated {generated_at.isoformat()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
