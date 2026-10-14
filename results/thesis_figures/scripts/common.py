"""Shared paths, source registry and plot style for the Chapter 4 figures and tables.

Inputs are the private run outputs, which are not in this repository. Set CH4_DATA_ROOT to
the folder that holds the private checkouts (gwas-agentic-ai, gwas-agentic-ai-postfreeze,
gwas-agentic-ai-mss, gwas-validation-data, ...), or override single paths with the CH4_*
variables in PATHS (see config.example.env). Every input is opened read-only. Hub records
are read with `git show v1.0-thesis:<path>`, so the hub working checkout is never touched.

Outputs go to CH4_OUT (default: build_output/ next to make_all.py), never to the committed
results/ folders.
"""
from __future__ import annotations

import csv
import gzip
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("CH4_OUT", str(HERE / "build_output")))
BUILD = ROOT / "build"
TABLES = ROOT / "tables"
FIGURES = ROOT / "figures"
SRC_DIR = BUILD / "sources"

_data_root = os.environ.get("CH4_DATA_ROOT")
DATA_ROOT = Path(_data_root) if _data_root else None


def _p(env: str, rel: str) -> Path | None:
    if env in os.environ:
        return Path(os.environ[env])
    return DATA_ROOT / rel if DATA_ROOT else None


PATHS = {
    "hub": _p("CH4_HUB", "gwas-agentic-ai"),
    "hub_results": _p("CH4_HUB_RESULTS", "gwas-agentic-ai/results"),
    "postfreeze": _p("CH4_POSTFREEZE", "gwas-agentic-ai-postfreeze"),
    "mss": _p("CH4_MSS", "gwas-agentic-ai-mss/results/baselines"),
    "mss_fixed": _p("CH4_MSS_FIXED", "gwas-agentic-ai-mss/results/baselines/corrected_2026-10-13"),
    "build_agent": _p("CH4_BUILD_AGENT", "gwas-build-agent-ready"),
    "suite": _p("CH4_SUITE", "gwas-agentic-ai-suite"),
    "howard_input": _p("CH4_HOWARD_INPUT", "gwas-validation-data/Howard_2019_test.tab"),
}


def missing_inputs() -> list[str]:
    """Names of PATHS entries that are unset or do not exist."""
    return [k for k, v in PATHS.items() if v is None or not v.exists()]


def require_data():
    gone = missing_inputs()
    if gone:
        sys.stderr.write(
            "Private run outputs not found (" + ", ".join(gone) + ").\n"
            "These scripts regenerate the thesis figures from the private run outputs; set\n"
            "CH4_DATA_ROOT or the CH4_* variables (see config.example.env). The published\n"
            "figures and tables are already in results/figures and results/tables.\n")
        raise SystemExit(3)


require_data()
for d in (BUILD, TABLES, FIGURES, SRC_DIR):
    d.mkdir(parents=True, exist_ok=True)
TAG = "v1.0-thesis"

HOWARD_RUN = "postgwas_positional_2026-10-07/howard2019-10k-2026-10-07-postgwas-positional-b"
STUDY_RUNS = {
    "Howard 2019": HOWARD_RUN,
    "x37 (GCST90270927)": "my_tests/anj-x37_controlled",
    "study_y (GCST003766)": "my_tests/anj-study_y_grch37",
}
H2_SHA = "423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d"


def short(path: Path | str) -> str:
    """Path as written in SOURCES.csv: relative to the private data root."""
    s = str(path)
    root = str(DATA_ROOT) + "/" if DATA_ROOT else None
    return s[len(root):] if root and s.startswith(root) else s


# ---------------------------------------------------------------- read helpers
def git_show(repo: str, relpath: str, rev: str = TAG) -> str:
    out = subprocess.run(
        ["git", "-C", str(PATHS[repo]), "show", f"{rev}:{relpath}"],
        check=True, capture_output=True, text=True,
    )
    return out.stdout


def tag_ref(repo: str, relpath: str, rev: str = TAG) -> str:
    return f"{short(PATHS[repo])}@{rev}:{relpath}"


def load_json(path: Path):
    with open(path, encoding="utf8") as fh:
        return json.load(fh)


def md_tables(text: str):
    """Yield (header, rows) for each Markdown table; rows are (line_no, cells)."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1]):
            header = [c.strip() for c in lines[i].strip("|").split("|")]
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].startswith("|"):
                rows.append((j + 1, [c.strip() for c in lines[j].strip("|").split("|")]))
                j += 1
            yield header, rows
            i = j
        else:
            i += 1


def find_table(text: str, first_header: str, contains: str | None = None):
    for header, rows in md_tables(text):
        if header[0] == first_header and (contains is None or contains in header):
            return header, rows
    raise KeyError(first_header)


def line_of(text: str, needle: str) -> int:
    for n, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return n
    raise KeyError(needle)


def gz_rows(path: Path):
    with gzip.open(path, "rt", encoding="utf8") as fh:
        yield from csv.DictReader(fh, delimiter="\t")


# ---------------------------------------------------------------- source registry
class Sources:
    """Collects (item, value, file, field) for SOURCES.csv; one JSONL per script."""

    def __init__(self, script: str):
        self.path = SRC_DIR / f"{script}.jsonl"
        self.path.write_text("")
        self.values: dict[str, object] = {}

    def add(self, item: str, value, file: str, field: str):
        rec = {"item": item, "value": "MISSING" if value is None else value, "file": file, "field": field}
        with open(self.path, "a", encoding="utf8") as fh:
            fh.write(json.dumps(rec) + "\n")
        self.values[item] = rec["value"]
        return value

    def missing(self, item: str, why: str):
        return self.add(item, None, "MISSING", why)


def all_sources() -> dict[str, dict]:
    out = {}
    for f in sorted(SRC_DIR.glob("*.jsonl")):
        for line in f.read_text().splitlines():
            r = json.loads(line)
            out[r["item"]] = r
    return out


# ---------------------------------------------------------------- style
# Okabe-Ito palette (colour-blind safe).
C = {
    "llm": "#CC79A7",          # purple: language model
    "det": "#0072B2",          # blue: deterministic
    "review": "#E69F00",       # amber: review
    "stop": "#D55E00",         # red/vermillion: stop / unsafe
    "correct": "#009E73",      # green
    "sky": "#56B4E9",
    "yellow": "#F0E442",
    "grey": "#999999",
    "black": "#000000",
}


def setup_mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "legend.fontsize": 8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "savefig.bbox": "tight",
        "pdf.fonttype": 42,
        "svg.hashsalt": "ch4",
    })
    return plt


def savefig(fig, name: str):
    fig.savefig(FIGURES / f"{name}.png", dpi=300, metadata={"Software": None})
    fig.savefig(FIGURES / f"{name}.pdf", metadata={"CreationDate": None, "ModDate": None})


def write_caption(name: str, caption: str):
    (FIGURES / f"{name}.caption.txt").write_text(caption.strip() + "\n")
