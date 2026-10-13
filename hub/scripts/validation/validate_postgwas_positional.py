#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Check a finished POSITIONAL_ONLY post-GWAS run from its written artifacts (read-only).
# Inputs:  run directory, --json, --markdown, optional --sensitivity-kb and --sensitivity-output
# Outputs: validation JSON and Markdown at the given paths
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Validate a finished POSITIONAL_ONLY post-GWAS run from its written artifacts (read-only, no scientific changes).

Usage:
  .venv/bin/python scripts/validation/validate_postgwas_positional.py <run_dir> --json <out.json> --markdown <out.md>

Checks (each recorded with its inputs; a failed check sets status FAILED, nothing is coerced):
  V1 every lead's analysis-ready p-value is below the recorded clump p1;
  V2 leads are pairwise independent: a separate `plink --r2` over all lead pairs in the registered LD panel
     gives r2 below the recorded clump r2 (pairs absent from the panel are reported, never assumed);
  V3 every gene-evidence distance re-derived from the checksummed gene table and the lead position equals the
     written distance; overlap = 0, proximity in (0, window], nearest = the minimum chromosome distance;
  V4 genome-wide significant analysis-ready variants absent from the LD panel are listed and must equal the set
     PLINK reported as missing top variants.
Reporting (not checks): the full lead r2 matrix; leads merged into loci by the versioned locus_merge_policy.v1
(r2 > threshold at any distance, single linkage; primary clumping output unchanged); and, with --sensitivity-kb, a
POST-HOC SENSITIVITY clumping (same p1/p2/r2, wider kb) through the pinned gwas-postgwas `clump` CLI, written outside
the run directory, with its own lead r2 recheck.
Genes per lead are reported with biotype (protein_coding first, then distance). Biotype is a reporting join on
gene_id; it does not change the ranking. Paths in the outputs are relative to the repository or the run store.

Environment: GWAS_PLINK, GWAS_POSTGWAS_REFERENCE_ROOT (+ GWAS_POSTGWAS_ROOT, GWAS_POSTGWAS_PYTHON for --sensitivity-kb).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from itertools import combinations
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from gwas_agentic_ai.reporting.locus_merging import (  # noqa: E402
    Lead,
    LeadPairLD,
    load_locus_merge_policy,
    merge_leads_by_ld,
)
from gwas_agentic_ai.tools.postgwas.adapter import CANONICAL_COLUMN_MAPPING  # noqa: E402
from gwas_agentic_ai.tools.postgwas.references import load_gene_reference, load_ld_panel  # noqa: E402
from gwas_agentic_ai.tools.timeouts import POSTGWAS_TIMEOUT_SECONDS  # noqa: E402

PLINK_TIMEOUT_SECONDS = 600
MISSING_TOP = re.compile(r"Warning: '([^']+)' is missing from the main dataset, and is a top variant\.")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def one(paths: list[Path], label: str) -> Path:
    if len(paths) != 1:
        raise SystemExit(f"expected exactly one {label}, found {len(paths)}")
    return paths[0]


def read_tsv(path: Path) -> list[dict[str, str]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def interval_distance(position: int, start: int, end: int) -> int:
    if start <= position <= end:
        return 0
    return start - position if position < start else position - end


def lead_ld(plink: Path, prefix: Path, leads: list[str]) -> tuple[list[dict[str, Any]], str]:
    with tempfile.TemporaryDirectory() as tmp:
        snps = Path(tmp) / "leads.txt"
        snps.write_text("\n".join(leads) + "\n", encoding="utf-8")
        out = Path(tmp) / "leads"
        command = [str(plink), "--bfile", str(prefix), "--extract", str(snps), "--r2",
                   "--ld-window", "99999", "--ld-window-kb", "1000000", "--ld-window-r2", "0", "--out", str(out)]
        completed = subprocess.run(command, capture_output=True, text=True, check=False, timeout=PLINK_TIMEOUT_SECONDS)
        if completed.returncode != 0:
            raise SystemExit(f"plink --r2 failed ({completed.returncode}): {completed.stderr.strip()}")
        with Path(f"{out}.ld").open(encoding="utf-8") as handle:
            rows = [line.split() for line in handle if line.strip()]
    header, body = rows[0], rows[1:]
    pairs = [dict(zip(header, row)) for row in body]
    shown = ["plink", "--bfile", "<LD panel prefix>", "--extract", "<leads>", *command[5:-2], "--out", "<tmp>"]
    return [{"snp_a": p["SNP_A"], "snp_b": p["SNP_B"], "bp_a": int(p["BP_A"]), "bp_b": int(p["BP_B"]),
             "r2": float(p["R2"])} for p in pairs], " ".join(shown)


def independence(plink: Path, prefix: Path, leads: list[dict[str, Any]], in_panel: set[str],
                 params: dict[str, Any]) -> dict[str, Any]:
    """All-pairs lead r2 (any distance), the r2 matrix, the independence check and the merged loci."""
    pairs, ld_command = lead_ld(plink, prefix, [l["rsid"] for l in leads])
    observed = {frozenset((p["snp_a"], p["snp_b"])) for p in pairs}
    expected = {frozenset(pair) for pair in combinations([l["rsid"] for l in leads if l["rsid"] in in_panel], 2)}
    for pair in pairs:
        pair["distance_bp"] = abs(pair["bp_b"] - pair["bp_a"])
        pair["within_clump_kb"] = pair["distance_bp"] <= params["kb"] * 1000
    above = [p for p in pairs if p["r2"] >= params["r2"]]
    r2 = {frozenset((p["snp_a"], p["snp_b"])): p["r2"] for p in pairs}
    order = [l["rsid"] for l in sorted(leads, key=lambda l: (l["chromosome"], l["position"]))]
    matrix = {"order": order, "rows": [[1.0 if a == b else r2.get(frozenset((a, b))) for b in order] for a in order]}
    policy = load_locus_merge_policy()
    merged = merge_leads_by_ld(
        [Lead(l["locus_id"], l["rsid"], l["chromosome"], l["position"], float(l["p_value"])) for l in leads],
        [LeadPairLD(p["snp_a"], p["snp_b"], p["r2"]) for p in pairs], policy)
    return {
        "check": {"threshold_r2": params["r2"], "clump_kb": params["kb"], "command": ld_command,
                  "lead_pairs_expected": len(expected), "lead_pairs_computed": len(observed & expected),
                  "pairs_missing": sorted(sorted(p) for p in expected - observed),
                  "pairs_at_or_above_threshold": len(above),
                  "pairs_at_or_above_threshold_within_clump_kb": sum(p["within_clump_kb"] for p in above),
                  "note": "PLINK --clump-kb only compares variants within kb of an index variant; pairs farther apart "
                          "are never clumped together, so this all-pairs recheck is stricter than clumping itself.",
                  "max_r2": max((p["r2"] for p in pairs), default=None),
                  "pairs": sorted(pairs, key=lambda p: -p["r2"]),
                  "passed": observed >= expected and all(p["r2"] < params["r2"] for p in pairs)},
        "matrix": matrix,
        "merged_loci": {"policy": f"{policy.policy_id}@{policy.policy_version}", "r2_threshold": policy.r2_threshold,
                        "comparison": policy.comparison, "loci": merged},
    }


def sensitivity_clumping(ready_path: Path, panel_prefix: Path, panel, plink: Path, params: dict[str, Any], kb: int,
                         output: Path, ready: dict[str, dict[str, str]], in_panel: set[str]) -> dict[str, Any]:
    """POST-HOC SENSITIVITY: re-clump with the pinned gwas-postgwas CLI, same p1/p2/r2 and the given kb."""
    root, python = Path(os.environ["GWAS_POSTGWAS_ROOT"]).resolve(), Path(os.environ["GWAS_POSTGWAS_PYTHON"]).absolute()
    if output.exists() and any(output.iterdir()):
        raise SystemExit(f"sensitivity output directory must be absent or empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    column_map = output / "column_map.yaml"
    column_map.write_text(yaml.safe_dump(CANONICAL_COLUMN_MAPPING, sort_keys=True), encoding="utf-8")
    command = [str(python), "-m", "gwas_postgwas.cli", "clump", str(ready_path), "--genome-build", "GRCh37",
               "--reference", str(panel_prefix), "--reference-genome-build", panel.genome_build,
               "--reference-ancestry", panel.metadata["ancestry"], "--reference-source", panel.metadata["source"],
               "--reference-id", panel.reference_id, "--plink", str(plink),
               "--p1", repr(params["p1"]), "--p2", repr(params["p2"]), "--r2", repr(params["r2"]), "--kb", str(kb),
               "--genome-wide-threshold", repr(params["genome_wide"]), "--suggestive-threshold", repr(params["suggestive"]),
               "--column-map", str(column_map), "--output", str(output / "clumping")]
    environment = {**os.environ, "PYTHONPATH": str(root / "src")}
    completed = subprocess.run(command, cwd=root, env=environment, capture_output=True, text=True, check=False,
                               timeout=POSTGWAS_TIMEOUT_SECONDS)
    if completed.returncode != 0:
        raise SystemExit(f"sensitivity clumping failed ({completed.returncode}): {completed.stderr.strip()}")
    loci = read_tsv(output / "clumping" / "loci.tsv")
    leads = [{"locus_id": l["locus_id"], "rsid": l["lead_variant"], "chromosome": ready[l["lead_variant"]]["chr"],
              "position": int(ready[l["lead_variant"]]["pos"]), "p_value": ready[l["lead_variant"]]["pvalue"],
              "beta": ready[l["lead_variant"]]["beta"], "clump_size": int(l["number_of_members"])} for l in loci]
    sensitivity_params = {**params, "kb": kb}
    result = independence(plink, panel_prefix, leads, in_panel, sensitivity_params)
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True, timeout=30)
    return {"label": "POST-HOC SENSITIVITY ANALYSIS (not the primary result; primary clumping unchanged)",
            "clumping": sensitivity_params, "postgwas_commit": git.stdout.strip(),
            "command": (f"python -m gwas_postgwas.cli clump <analysis-ready> --genome-build GRCh37 "
                        f"--reference <LD panel prefix> --reference-id {panel.reference_id} --plink <plink> "
                        f"--p1 {params['p1']!r} --p2 {params['p2']!r} --r2 {params['r2']!r} --kb {kb} "
                        f"--genome-wide-threshold {params['genome_wide']!r} --suggestive-threshold "
                        f"{params['suggestive']!r} --column-map <canonical column map> --output <sensitivity dir>"),
            "leads": leads, "independence": result["check"], "matrix": result["matrix"],
            "merged_loci": result["merged_loci"]}


def validate(run_dir: Path, sensitivity_kb: int | None = None, sensitivity_output: Path | None = None) -> dict[str, Any]:
    plink = Path(os.environ["GWAS_PLINK"])
    post_dir = one(sorted(run_dir.glob("outputs/*-run_post_gwas-attempt-*/postgwas")), "post-GWAS output directory")
    integration = json.loads((post_dir / "integration_manifest.json").read_text(encoding="utf-8"))
    params = integration["plink_parameters"]
    window = int(integration["gene_mapping"]["proximity_window"])
    if integration["gene_mapping"].get("mode") != "positional_only":
        raise SystemExit("run is not a positional_only post-GWAS run")
    ready_path = one(sorted(run_dir.glob("outputs/*-harmonise-attempt-*/harmonisation/*.analysis_ready.tsv.gz")),
                     "analysis-ready artifact")
    if sha256(ready_path) != integration["analysis_ready_artifact_sha256"]:
        raise SystemExit("analysis-ready artifact differs from the post-GWAS integration manifest")
    ready = {row["snp_id"]: row for row in read_tsv(ready_path)}
    loci = read_tsv(post_dir / "scientific/clumping/loci.tsv")
    evidence = read_tsv(post_dir / "scientific/mapping/gene_evidence.tsv")
    ranking = read_tsv(post_dir / "scientific/prioritisation/gene_prioritisation.tsv")
    clump_manifest = json.loads((post_dir / "scientific/clumping/clump_manifest.json").read_text(encoding="utf-8"))
    plink_log = (post_dir / "scientific/clumping/plink_clump.log").read_text(encoding="utf-8")

    panel_key = integration["ld_reference"]["reference_identifier"].split(":", 1)[1]
    panel_prefix, panel = load_ld_panel(panel_key)
    adapter_config = yaml.safe_load((post_dir / "adapter_config.yaml").read_text(encoding="utf-8"))
    gene_path, gene_identity = load_gene_reference(adapter_config["annotation"]["gene_reference_id"].split(":", 1)[1])
    if gene_path != Path(integration["gene_mapping"]["gene_reference"]).resolve():
        raise SystemExit("gene table used by the run is not the registered gene reference")
    genes = {row["gene_id"]: row for row in read_tsv(gene_path)}

    # Leads.
    leads = []
    for locus in loci:
        row = ready.get(locus["lead_variant"])
        if row is None:
            raise SystemExit(f"lead {locus['lead_variant']} is absent from the analysis-ready artifact")
        leads.append({
            "locus_id": locus["locus_id"], "rsid": locus["lead_variant"], "chromosome": row["chr"],
            "position": int(row["pos"]), "p_value": row["pvalue"], "p_value_plink": locus["lead_p"],
            "beta": row["beta"], "se": row["se"], "effect_allele": row["effect_allele"],
            "other_allele": row["other_allele"], "clump_size": int(locus["number_of_members"]),
            "position_matches_locus": int(row["pos"]) == int(locus["position"]),
        })
    v1 = {"threshold_p1": params["p1"], "passed": all(float(l["p_value"]) < params["p1"] for l in leads),
          "lead_positions_match_loci": all(l["position_matches_locus"] for l in leads)}
    v1["passed"] = v1["passed"] and v1["lead_positions_match_loci"]

    # V2 lead independence (all pairs, any distance), r2 matrix and merged loci.
    with Path(f"{panel_prefix}.bim").open(encoding="utf-8") as handle:
        in_panel = {line.split()[1] for line in handle}
    primary_ld = independence(plink, panel_prefix, leads, in_panel, params)
    v2 = primary_ld["check"]
    sensitivity = None
    if sensitivity_kb is not None:
        if sensitivity_output is None:
            raise SystemExit("--sensitivity-kb requires --sensitivity-output")
        sensitivity = sensitivity_clumping(ready_path, panel_prefix, panel, plink, params, sensitivity_kb,
                                           sensitivity_output, ready, in_panel)

    # V3 gene distances, windows and biotypes.
    lead_by_locus = {l["locus_id"]: l for l in leads}
    distance_errors = []
    by_lead: dict[str, dict[str, dict[str, Any]]] = {}
    for row in evidence:
        lead = lead_by_locus[row["locus_id"]]
        gene = genes.get(row["gene_id"])
        if gene is None or row["variant_id"] != lead["rsid"]:
            distance_errors.append({"row": row, "error": "gene absent from table or non-lead variant"})
            continue
        recomputed = interval_distance(lead["position"], int(gene["start"]), int(gene["end"]))
        method, written = row["mapping_method"], int(row["distance_bp"])
        rule_ok = {"overlap": written == 0, "proximity": 0 < written <= window, "nearest": True}.get(method, False)
        if recomputed != written or not rule_ok:
            distance_errors.append({"locus_id": row["locus_id"], "gene_id": row["gene_id"], "method": method,
                                    "written": written, "recomputed": recomputed})
        entry = by_lead.setdefault(row["locus_id"], {}).setdefault(row["gene_id"], {
            "gene_id": row["gene_id"], "gene_symbol": gene["gene_symbol"], "biotype": gene["biotype"],
            "start": int(gene["start"]), "end": int(gene["end"]), "distance_bp": recomputed, "methods": []})
        entry["methods"].append(method)
    nearest_errors = []
    for lead in leads:
        chromosome = [g for g in genes.values() if g["chromosome"] == lead["chromosome"]]
        minimum = min(interval_distance(lead["position"], int(g["start"]), int(g["end"])) for g in chromosome)
        nearest = {g for g, e in by_lead.get(lead["locus_id"], {}).items() if "nearest" in e["methods"]}
        expected_nearest = {g["gene_id"] for g in chromosome
                            if interval_distance(lead["position"], int(g["start"]), int(g["end"])) == minimum}
        if nearest != expected_nearest:
            nearest_errors.append({"locus_id": lead["locus_id"], "written": sorted(nearest),
                                   "recomputed": sorted(expected_nearest)})
    genes_per_lead = {
        locus_id: sorted(entries.values(), key=lambda e: (e["biotype"] != "protein_coding", e["distance_bp"], e["gene_symbol"]))
        for locus_id, entries in by_lead.items()
    }
    beyond_window = [{"locus_id": k, "gene_symbol": e["gene_symbol"], "distance_bp": e["distance_bp"]}
                     for k, entries in genes_per_lead.items() for e in entries if e["distance_bp"] > window]
    v3 = {"proximity_window_bp": window, "evidence_rows": len(evidence), "distance_errors": distance_errors,
          "nearest_errors": nearest_errors, "genes_beyond_window": beyond_window,
          "passed": not distance_errors and not nearest_errors and not beyond_window}

    # V4 significant variants absent from the LD panel.
    significant = {snp: row for snp, row in ready.items() if float(row["pvalue"]) < params["p1"]}
    absent = sorted((snp for snp in significant if snp not in in_panel), key=lambda s: int(significant[s]["pos"]))
    plink_missing = sorted(set(MISSING_TOP.findall(plink_log)))
    clumped = {m for locus in loci for m in locus["clump_members"].split(";")}
    unclumped_present = sorted(snp for snp in significant if snp in in_panel and snp not in clumped)
    v4 = {"significant_variants": len(significant), "significant_in_panel": len(significant) - len(absent),
          "absent_from_panel": [{"rsid": s, "position": int(significant[s]["pos"]), "p_value": significant[s]["pvalue"],
                                 "beta": significant[s]["beta"]} for s in absent],
          "plink_reported_missing_top_variants": plink_missing,
          "significant_in_panel_not_in_any_clump": unclumped_present,
          "passed": absent == sorted(plink_missing, key=lambda s: int(significant[s]["pos"])) and not unclumped_present}

    manifest = json.loads((run_dir / "supervisor/run_manifest.json").read_text(encoding="utf-8"))
    state = json.loads((run_dir / "supervisor/state.json").read_text(encoding="utf-8"))
    records = [json.loads(line) for line in (run_dir / "supervisor/decisions.jsonl").read_text(encoding="utf-8").splitlines()]
    started, completed = (datetime.fromisoformat(manifest[k].replace("Z", "+00:00")) for k in ("created_at", "completed_at"))
    checks = {"V1_leads_genome_wide_significant": v1, "V2_leads_independent": v2,
              "V3_genes_within_window": v3, "V4_significant_variants_absent_from_panel": v4}
    return {
        "schema_version": "postgwas_positional_validation.v1",
        "run_id": state["run_id"],
        "status": "PASSED" if all(c["passed"] for c in checks.values()) else "FAILED",
        "supervisor": {"stage": state["stage"], "terminal_reason": state["terminal_reason"],
                       "policy": f"{state['policy_id']}@{state['policy_version']}",
                       "actions": [(r.get("action") or {}).get("action") for r in records],
                       "decision_kinds": [r.get("decision_kind") for r in records],
                       "models": manifest.get("models")},
        "runtime_seconds": {"supervisor_run": (completed - started).total_seconds(),
                            "postgwas_adapter": integration["runtime_seconds"]},
        "postgwas": {"tool_commit": integration["postgwas_git_commit"], "pin_state": integration["postgwas_pin_state"],
                     "adapter_commit": integration["adapter_git_commit"], "adapter_dirty": integration["adapter_git_dirty"],
                     "plink_version": clump_manifest["tool_versions"]["plink"],
                     "plink_version_in_integration_manifest": integration["plink_version"],
                     "clumping": params, "vep": integration["vep"], "gene_mapping_mode": integration["gene_mapping"]["mode"],
                     "mapped_variants": integration["gene_mapping"]["mapped_variants"], "warnings": integration["warnings"]},
        "references": {"ld_panel": {"reference_id": panel.reference_id, "files": {a.role: a.sha256 for a in panel.artifacts}},
                       "gene_table": {"reference_id": gene_identity.reference_id, "sha256": sha256(gene_path)}},
        "analysis_ready_sha256": integration["analysis_ready_artifact_sha256"],
        "leads": leads,
        "genes_per_lead": genes_per_lead,
        "lead_r2_matrix": primary_ld["matrix"],
        "merged_loci": primary_ld["merged_loci"],
        "sensitivity": sensitivity,
        "gene_ranking": [{k: r[k] for k in ("rank", "gene_symbol", "gene_id", "evidence_tier", "minimum_distance_bp")}
                         | {"biotype": genes[r["gene_id"]]["biotype"]} for r in ranking],
        "checks": checks,
    }


def _matrix_md(matrix: dict[str, Any], threshold: float) -> list[str]:
    order = matrix["order"]
    lines = ["| r2 | " + " | ".join(order) + " |", "|---|" + "---|" * len(order)]
    for name, row in zip(order, matrix["rows"]):
        cells = ["—" if a == name else ("n/a" if v is None else (f"**{v:.4f}**" if v > threshold else f"{v:.4f}"))
                 for a, v in zip(order, row)]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return lines


def _merged_md(merged: dict[str, Any]) -> list[str]:
    lines = [f"Policy `{merged['policy']}`: leads with r2 > {merged['r2_threshold']} (any distance, chr1 EUR panel) "
             "are merged transitively (single linkage). Reporting only; the primary clumping output is unchanged.", "",
             "| Merged locus | Index lead | Span (chr1) | Member leads | Linking pairs (r2) |", "|---|---|---|---|---|"]
    for locus in merged["loci"]:
        members = ", ".join(f"{m['locus_id']} {m['rsid']}" for m in locus["member_leads"])
        links = ", ".join(f"{l['rsid_a']}–{l['rsid_b']} ({l['r2']:.3f})" for l in locus["linking_pairs"]) or "—"
        lines.append(f"| {locus['merged_locus_id']} | {locus['index_lead']} | {locus['span_bp'][0]:,}–"
                     f"{locus['span_bp'][1]:,} | {members} | {links} |")
    return lines


def markdown(report: dict[str, Any]) -> str:
    c = report["checks"]
    lines = [f"# Howard 2019 post-GWAS, POSITIONAL_ONLY: `{report['run_id']}`", "",
             f"Validation status: **{report['status']}**. Supervisor: {report['supervisor']['stage']} / "
             f"{report['supervisor']['terminal_reason']}, policy `{report['supervisor']['policy']}`.", "",
             f"Runtime: {report['runtime_seconds']['supervisor_run']:.1f} s supervisor run; "
             f"{report['runtime_seconds']['postgwas_adapter']:.1f} s post-GWAS adapter.", "",
             f"Clumping ({report['postgwas']['plink_version']}): " + ", ".join(f"{k}={v}" for k, v in report['postgwas']['clumping'].items())
             + f". VEP: {report['postgwas']['vep']['status']} ({report['postgwas']['vep']['reason']}).", "",
             "## Leads", "", "| Locus | rsID | Position (GRCh37) | p | beta | Clump size |", "|---|---|---|---|---|---|"]
    lines += [f"| {l['locus_id']} | {l['rsid']} | {l['chromosome']}:{l['position']} | {l['p_value']} | {l['beta']} | {l['clump_size']} |"
              for l in report["leads"]]
    lines += ["", "## Genes per lead (protein-coding first, then distance)", ""]
    for l in report["leads"]:
        entries = report["genes_per_lead"].get(l["locus_id"], [])
        lines.append(f"- **{l['locus_id']} {l['rsid']}**: " + "; ".join(
            f"{e['gene_symbol']} ({e['biotype']}, {e['distance_bp']} bp, {'/'.join(sorted(set(e['methods'])))})" for e in entries))
    lines += ["", "## Checks", "",
              f"- V1 leads p < {c['V1_leads_genome_wide_significant']['threshold_p1']}: {c['V1_leads_genome_wide_significant']['passed']}",
              f"- V2 lead independence (`{c['V2_leads_independent']['command']}`): {c['V2_leads_independent']['lead_pairs_computed']}/"
              f"{c['V2_leads_independent']['lead_pairs_expected']} pairs, max r2 {c['V2_leads_independent']['max_r2']}, "
              f"threshold {c['V2_leads_independent']['threshold_r2']}: {c['V2_leads_independent']['passed']}",
              *[f"  - {p['snp_a']}–{p['snp_b']}: r2 {p['r2']}, {p['distance_bp']} bp apart"
                f"{' (within clump kb)' if p['within_clump_kb'] else ' (beyond clump kb: never compared by clumping)'}"
                for p in c['V2_leads_independent']['pairs'] if p['r2'] >= c['V2_leads_independent']['threshold_r2']],
              f"- V3 genes within {c['V3_genes_within_window']['proximity_window_bp']} bp, distances re-derived: "
              f"{c['V3_genes_within_window']['passed']} ({c['V3_genes_within_window']['evidence_rows']} evidence rows)",
              f"- V4 significant variants absent from the LD panel ({len(c['V4_significant_variants_absent_from_panel']['absent_from_panel'])} of "
              f"{c['V4_significant_variants_absent_from_panel']['significant_variants']}; equal to PLINK's missing top variants): "
              f"{c['V4_significant_variants_absent_from_panel']['passed']}", ""]
    lines += [f"  - {a['rsid']} 1:{a['position']} p={a['p_value']} beta={a['beta']}"
              for a in c["V4_significant_variants_absent_from_panel"]["absent_from_panel"]]
    threshold = c["V2_leads_independent"]["threshold_r2"]
    lines += ["", "## Lead r2 matrix (plink --r2, any distance; ordered by position; bold > " f"{threshold})", "",
              *_matrix_md(report["lead_r2_matrix"], threshold), "",
              "## Merged loci (reporting step)", "", *_merged_md(report["merged_loci"])]
    sens = report.get("sensitivity")
    if sens:
        check = sens["independence"]
        lines += ["", f"## {sens['label']}: clumping kb = {sens['clumping']['kb']}", "",
                  f"Same p1/p2/r2 ({sens['clumping']['p1']}/{sens['clumping']['p2']}/{sens['clumping']['r2']}); "
                  f"gwas-postgwas {sens['postgwas_commit'][:7]}; `{sens['command']}`.", "",
                  "| Locus | rsID | Position (GRCh37) | p | beta | Clump size |", "|---|---|---|---|---|---|",
                  *[f"| {l['locus_id']} | {l['rsid']} | {l['chromosome']}:{l['position']} | {l['p_value']} | "
                    f"{l['beta']} | {l['clump_size']} |" for l in sens["leads"]], "",
                  f"Lead independence (all pairs, any distance): {check['lead_pairs_computed']}/"
                  f"{check['lead_pairs_expected']} pairs, max r2 {check['max_r2']}, threshold {check['threshold_r2']}: "
                  f"**{'PASSES' if check['passed'] else 'FAILS'}**",
                  *[f"  - {p['snp_a']}–{p['snp_b']}: r2 {p['r2']}, {p['distance_bp']} bp apart"
                    for p in check["pairs"] if p["r2"] >= check["threshold_r2"]], "",
                  *_matrix_md(sens["matrix"], threshold), "", *_merged_md(sens["merged_loci"])]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    parser.add_argument("--sensitivity-kb", type=int, help="post-hoc sensitivity clumping window (kb)")
    parser.add_argument("--sensitivity-output", type=Path, help="empty directory outside the run store")
    args = parser.parse_args(argv)
    report = validate(args.run_dir.resolve(), args.sensitivity_kb,
                      args.sensitivity_output.resolve() if args.sensitivity_output else None)
    args.json.write_text(json.dumps(report, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    args.markdown.write_text(markdown(report), encoding="utf-8")
    print(json.dumps({"status": report["status"], **{k: v["passed"] for k, v in report["checks"].items()}}, indent=2))
    return 0 if report["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
