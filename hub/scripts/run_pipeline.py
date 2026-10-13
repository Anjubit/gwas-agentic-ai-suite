#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Run one governed build -> harmonise pass without the Supervisor.
# Inputs:  run_config YAML; optional --run-id and --results; GWAS_BUILD_AGENT_ROOT, GWAS_HARMONISER_*, GWAS_HARMONISATION_REFERENCE_ROOT
# Outputs: run directory <results>/<run_id>/ with build resolution, H1/H2 and manifest
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Run one governed build -> harmonise pass from a run_config.v1 YAML into results/<run_id>/.

Environment: GWAS_BUILD_AGENT_ROOT, GWAS_HARMONISER_ROOT, GWAS_HARMONISER_PYTHON,
GWAS_HARMONISATION_REFERENCE_ROOT (plus any ${VAR} the run config uses).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gwas_agentic_ai.orchestration.pipeline import run_build_and_harmonise  # noqa: E402
from gwas_agentic_ai.orchestration.run_config import harmonisation_reference_identity, load_run_config  # noqa: E402
from gwas_agentic_ai.provenance.run_store import RunStore  # noqa: E402
from gwas_agentic_ai.tools.build_resolver import GenomeBuildResolverAdapter  # noqa: E402
from gwas_agentic_ai.tools.harmonisation import AuthoritativeHarmonisationAdapter  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--run-id", help="override run_id (run IDs are never reused)")
    parser.add_argument("--results", type=Path, default=None, help="results root (default: <repo>/results)")
    args = parser.parse_args(argv)
    config = load_run_config(args.config)
    run_id = args.run_id or config.run_id
    identity = harmonisation_reference_identity(
        ROOT / "benchmarks" / "truth_sets" / "harmonisation" / "reference_checksums.yaml",
        Path(os.environ["GWAS_HARMONISATION_REFERENCE_ROOT"]),
        include_af=config.palindrome_eaf_rule,
    )
    result = run_build_and_harmonise(
        run_id=run_id,
        summary_path=config.summary_path,
        metadata_path=config.metadata_path,
        gate_policy=config.gate_policy,
        mapping_path=config.mapping_path,
        study_config_path=config.study_config_path,
        qc_profile_path=config.qc_profile_path,
        reference_bundle_path=config.reference_bundle_path,
        harmonisation_references=[identity],
        palindrome_eaf_rule=config.palindrome_eaf_rule,
        build_port=GenomeBuildResolverAdapter(implementation_root=os.environ["GWAS_BUILD_AGENT_ROOT"]),
        harmonisation_port=AuthoritativeHarmonisationAdapter(
            implementation_root=os.environ["GWAS_HARMONISER_ROOT"],
            python_executable=os.environ["GWAS_HARMONISER_PYTHON"],
        ),
        store=RunStore(args.results) if args.results else RunStore(),
    )
    print(json.dumps({"run_id": result.run_id, "status": result.status, "path": str(result.path), **result.index_entry}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
