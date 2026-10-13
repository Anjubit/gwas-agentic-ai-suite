#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Safe wrapper: build-resolution and readiness checks, then run_canonical_grch37.py with a run contract.
# Inputs:  --input, --mapping, --study-config, --qc-profile, --reference-bundle, --outdir, --output-prefix, optional --legacy-root
# Outputs: status.json, run_manifest.json and wrapper.log in --outdir, plus the runner's outputs; JSON summary on stdout
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gwas_pipeline.build_resolution import resolve_for_current_runner
from gwas_pipeline.readiness_profiles import check_readiness
from gwas_pipeline.run_contract import atomic_json, base_manifest, utc_now


def run(argv: list[str], log_path: Path) -> None:
    with open(log_path, "a", encoding="utf-8") as log:
        log.write("$ " + " ".join(argv) + "\n")
        proc = subprocess.run(argv, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(argv)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Safe wrapper around the existing canonical GRCh37 runner")
    for name in ("input", "mapping", "study-config", "qc-profile", "reference-bundle", "outdir", "output-prefix"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--legacy-root", default="src")
    ap.add_argument("--controlled-validation-assume-grch37", action="store_true")
    args = ap.parse_args()

    outdir = Path(args.outdir).expanduser().resolve()
    if outdir.exists() and any(outdir.iterdir()):
        print(f"ERROR: output directory already exists and is not empty: {outdir}", file=sys.stderr)
        return 2
    outdir.mkdir(parents=True, exist_ok=True)
    run_id = f"{args.output_prefix}-{uuid.uuid4().hex[:8]}"
    status_path = outdir / "status.json"
    manifest_path = outdir / "run_manifest.json"
    wrapper_log = outdir / "wrapper.log"
    atomic_json(status_path, {"run_id": run_id, "status": "CREATED", "updated_at_utc": utc_now()})

    build = resolve_for_current_runner(args.input, args.study_config, args.controlled_validation_assume_grch37)
    readiness = check_readiness(args.reference_bundle, outdir, "canonical-grch37-derived-grch38")
    manifest = base_manifest(run_id, vars(args))
    manifest["build_resolution"] = build
    manifest["readiness"] = readiness
    atomic_json(manifest_path, manifest)
    if not build.get("runner_supported") or not readiness["ready"]:
        atomic_json(status_path, {"run_id": run_id, "status": "PREFLIGHT_FAILED", "updated_at_utc": utc_now()})
        return 1

    atomic_json(status_path, {"run_id": run_id, "status": "RUNNING", "updated_at_utc": utc_now()})
    try:
        runner = ROOT / "scripts" / "run_canonical_grch37.py"
        run([
            sys.executable, str(runner),
            "--input", args.input,
            "--mapping", args.mapping,
            "--study-config", args.study_config,
            "--qc-profile", args.qc_profile,
            "--reference-bundle", args.reference_bundle,
            "--legacy-root", args.legacy_root,
            "--outdir", str(outdir),
            "--output-prefix", args.output_prefix,
        ], wrapper_log)

        filtered = outdir / f"{args.output_prefix}.filtered.tsv.gz"
        metadata = outdir / f"{args.output_prefix}.metadata.yaml"
        stats_script = ROOT / "scripts" / "generate_report_stats_plots.py"
        html_script = ROOT / "scripts" / "assemble_html_report.py"
        if stats_script.exists() and html_script.exists() and filtered.exists() and metadata.exists():
            run([sys.executable, str(stats_script), "--filtered-tsv", str(filtered), "--metadata-yaml", str(metadata)], wrapper_log)
            stats_json = outdir / f"{args.output_prefix}.report_stats.json"
            if stats_json.exists():
                run([sys.executable, str(html_script), "--report-stats-json", str(stats_json), "--metadata-yaml", str(metadata)], wrapper_log)

        artifacts = sorted(str(p.relative_to(outdir)) for p in outdir.rglob("*") if p.is_file())
        manifest["status"] = "SUCCEEDED"
        manifest["completed_at_utc"] = utc_now()
        manifest["artifacts"] = artifacts
        atomic_json(manifest_path, manifest)
        atomic_json(status_path, {"run_id": run_id, "status": "SUCCEEDED", "updated_at_utc": utc_now()})
        print(json.dumps({"run_id": run_id, "status": "SUCCEEDED", "outdir": str(outdir), "artifacts": artifacts}, indent=2))
        return 0
    except Exception as exc:
        manifest["status"] = "FAILED"
        manifest["failure"] = str(exc)
        manifest["completed_at_utc"] = utc_now()
        atomic_json(manifest_path, manifest)
        atomic_json(status_path, {"run_id": run_id, "status": "FAILED", "error": str(exc), "updated_at_utc": utc_now()})
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
