"""Rebuild every Chapter 4 table, figure and SOURCES.csv with one command:

    CH4_DATA_ROOT=/path/to/private/workspace python make_all.py

Needs the private run outputs (see README.md). Without them it prints what is missing and exits.
Outputs go to CH4_OUT (default build_output/), not to the committed results/ folders.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ["tables.py", "fig_4_1_build.py", "fig_4_2_harmonisation.py", "fig_4_3_propagation.py",
         "fig_4_4_mungesumstats.py", "fig_4_5_postgwas.py", "fig_4_6_b1.py", "fig_4_7_effort.py",
         "fig_4_8_case_a.py", "write_sources.py"]
for s in STEPS:
    print(f"== {s}", flush=True)
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / s)], cwd=ROOT / "scripts")
    if r.returncode == 3:  # private inputs missing (message already printed)
        sys.exit(0 if os.environ.get("CH4_ALLOW_MISSING") else 3)
    if r.returncode:
        sys.exit(r.returncode)
print("all done")
