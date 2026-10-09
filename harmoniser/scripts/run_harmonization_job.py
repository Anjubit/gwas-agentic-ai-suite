#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: run_harmonization_job.py JOB_SPEC.json", file=sys.stderr)
        return 2
    spec_path = Path(sys.argv[1]).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    argv = [sys.executable, str(ROOT / "scripts" / "harmonize_gwas.py")]
    for key in ("input", "mapping", "study_config", "qc_profile", "reference_bundle", "outdir", "output_prefix"):
        argv += ["--" + key.replace("_", "-"), str(spec[key])]
    if spec.get("legacy_root"):
        argv += ["--legacy-root", str(spec["legacy_root"])]
    if spec.get("controlled_validation_assume_grch37"):
        argv.append("--controlled-validation-assume-grch37")
    return subprocess.call(argv, cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
