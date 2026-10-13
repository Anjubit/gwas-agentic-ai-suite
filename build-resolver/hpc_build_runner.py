# ----------------------------------------------------------------------------
# What:    Copy the first rows of a summary-statistics file from an HPC host over SSH and run the build agent locally.
# Inputs:  remote file path, --name, optional --rows/--sample-size; GWAS_HPC_HOST, GWAS_BUILD_AGENT_EXECUTABLE, GWAS_BUILD_REFERENCE_ROOT
# Outputs: ~/gwas-build-agent-data/results/<name>/ (build JSON and HTML report)
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
import argparse
import os
import shlex
import subprocess
import tempfile
from pathlib import Path


def _required_env(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} is not set; source setup_env.sh at the repository root")
    return value


HPC_HOST = _required_env("GWAS_HPC_HOST")

AGENT = _required_env("GWAS_BUILD_AGENT_EXECUTABLE")

GRCH37 = os.path.join(_required_env("GWAS_BUILD_REFERENCE_ROOT"), "grch37_1kg_dbsnp151.txt.gz")
GRCH38 = os.path.join(_required_env("GWAS_BUILD_REFERENCE_ROOT"), "grch38_1kg_dbsnp151.txt.gz")

RESULTS_ROOT = Path.home() / "gwas-build-agent-data" / "results"


def main():
    parser = argparse.ArgumentParser(
        description="Read a small GWAS sample from HPC and run GWAS Build Agent locally."
    )

    parser.add_argument(
        "remote_file",
        help="Full path to the GWAS summary-statistics file on HPC",
    )

    parser.add_argument(
        "--name",
        required=True,
        help="Name of the result folder",
    )

    parser.add_argument(
        "--rows",
        type=int,
        default=10001,
        help="Number of lines to retrieve from HPC",
    )

    parser.add_argument(
        "--sample-size",
        type=int,
        default=2000,
        help="Number of variants for build inference",
    )

    args = parser.parse_args()

    output_dir = RESULTS_ROOT / args.name
    output_dir.mkdir(parents=True, exist_ok=True)

    print("======================================")
    print("GWAS Build Agent - HPC Bridge")
    print("======================================")
    print(f"HPC: {HPC_HOST}")
    print(f"Remote GWAS: {args.remote_file}")
    print(f"Rows requested: {args.rows}")
    print()
    print("The GWAS Build Agent will run on this Mac.")
    print()

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".tab",
            delete=False,
        ) as tmp:
            temp_path = tmp.name

            remote_command = (
                f"head -n {args.rows} "
                f"{shlex.quote(args.remote_file)}"
            )

            print("Connecting to HPC and requesting GWAS sample...")

            subprocess.run(
                ["ssh", HPC_HOST, remote_command],
                stdout=tmp,
                check=True,
            )

        print(f"Temporary sample created on Mac: {temp_path}")

        line_count = 0
        with open(temp_path, "rb") as handle:
            for _ in handle:
                line_count += 1

        print(f"Lines received: {line_count}")

        if line_count < 2:
            raise RuntimeError(
                "The HPC returned no usable GWAS data."
            )

        print()
        print("Running GWAS Build Agent locally...")
        print()

        agent_command = [
            AGENT,
            "detect",
            temp_path,
            "--infer-coordinates",
            "--grch37-reference",
            GRCH37,
            "--grch38-reference",
            GRCH38,
            "--sample-size",
            str(args.sample_size),
            "--output",
            str(output_dir),
            "--json",
        ]

        subprocess.run(
            agent_command,
            check=True,
        )

        print()
        print("======================================")
        print("Finished")
        print("======================================")
        print(f"Results: {output_dir}")
        print(f"HTML: {output_dir / 'html' / 'index.html'}")

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
            print()
            print("Temporary GWAS sample deleted from Mac.")


if __name__ == "__main__":
    main()
