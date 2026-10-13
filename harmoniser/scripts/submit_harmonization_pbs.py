#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Write a job specification and submit a harmonisation job to PBS with qsub.
# Inputs:  the harmonize_gwas.py path arguments; optional --ncpus, --memory, --walltime, --queue, --project
# Outputs: job_spec.json, pbs_job_id.txt and PBS log paths in the run directory; JSON summary on stdout
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SAFE_MEM = re.compile(r"^[1-9][0-9]*(?:mb|gb|tb)$", re.I)
SAFE_WALL = re.compile(r"^[0-9]{1,3}:[0-5][0-9]:[0-5][0-9]$")
SAFE_QUEUE = re.compile(r"^[A-Za-z0-9_.-]+$")


def abs_existing(value: str, label: str) -> str:
    p = Path(value).expanduser().resolve()
    if not p.exists():
        raise ValueError(f"{label} does not exist: {p}")
    return str(p)


def main() -> int:
    ap = argparse.ArgumentParser()
    for name in ("input", "mapping", "study-config", "qc-profile", "reference-bundle", "run-root", "output-prefix"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--ncpus", type=int, default=8)
    ap.add_argument("--memory", default="32gb")
    ap.add_argument("--walltime", default="08:00:00")
    ap.add_argument("--queue")
    ap.add_argument("--project")
    args = ap.parse_args()
    if args.ncpus < 1 or args.ncpus > 256:
        raise SystemExit("invalid --ncpus")
    if not SAFE_MEM.match(args.memory):
        raise SystemExit("invalid --memory, e.g. 32gb")
    if not SAFE_WALL.match(args.walltime):
        raise SystemExit("invalid --walltime, e.g. 08:00:00")
    for value, label in ((args.queue, "queue"), (args.project, "project")):
        if value and not SAFE_QUEUE.match(value):
            raise SystemExit(f"invalid {label}")

    run_root = Path(args.run_root).expanduser().resolve()
    run_root.mkdir(parents=True, exist_ok=True)
    run_id = f"{args.output_prefix}-{uuid.uuid4().hex[:8]}"
    run_dir = run_root / run_id
    if run_dir.exists():
        raise SystemExit(f"run directory already exists: {run_dir}")
    run_dir.mkdir()
    outdir = run_dir / "output"

    spec = {
        "run_id": run_id,
        "input": abs_existing(args.input, "input"),
        "mapping": abs_existing(args.mapping, "mapping"),
        "study_config": abs_existing(args.study_config, "study-config"),
        "qc_profile": abs_existing(args.qc_profile, "qc-profile"),
        "reference_bundle": abs_existing(args.reference_bundle, "reference-bundle"),
        "outdir": str(outdir),
        "output_prefix": args.output_prefix,
        "legacy_root": "src",
    }
    spec_path = run_dir / "job_spec.json"
    spec_path.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    template = ROOT / "pbs" / "harmonization.pbs.template"
    stdout = run_dir / "pbs.stdout.log"
    stderr = run_dir / "pbs.stderr.log"
    resources = f"ncpus={args.ncpus},mem={args.memory},walltime={args.walltime}"
    cmd = ["qsub", "-N", run_id[:50], "-l", resources, "-o", str(stdout), "-e", str(stderr),
           "-v", f"JOB_SPEC={spec_path},REPO_ROOT={ROOT}"]
    if args.queue:
        cmd += ["-q", args.queue]
    if args.project:
        cmd += ["-P", args.project]
    cmd.append(str(template))
    try:
        proc = subprocess.run(cmd, text=True, capture_output=True, check=True)
    except FileNotFoundError:
        print("ERROR: qsub not found. Run this submitter on the PBS login node.", file=sys.stderr)
        return 127
    except subprocess.CalledProcessError as exc:
        print(exc.stderr or exc.stdout, file=sys.stderr)
        return exc.returncode
    job_id = proc.stdout.strip()
    (run_dir / "pbs_job_id.txt").write_text(job_id + "\n", encoding="utf-8")
    print(json.dumps({"run_id": run_id, "job_id": job_id, "run_dir": str(run_dir), "job_spec": str(spec_path)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
