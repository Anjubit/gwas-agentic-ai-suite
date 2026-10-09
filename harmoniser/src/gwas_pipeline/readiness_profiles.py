from __future__ import annotations

import glob
import importlib
import json
import os
from pathlib import Path
from typing import Any

import yaml

PROFILE_REQUIREMENTS = {
    "canonical-grch37-derived-grch38": [
        "grch37.fasta.path",
        "grch37.fasta.index_path",
        "grch37.dbsnp.path",
        "grch37.dbsnp.index_path",
        "chains.grch37_to_grch38.path",
    ],
    "full-two-build-reference": [
        "grch37.fasta.path", "grch37.fasta.index_path",
        "grch37.dbsnp.path", "grch37.dbsnp.index_path",
        "grch37.af.path", "grch37.af.index_path",
        "grch38.fasta.path", "grch38.fasta.index_path",
        "grch38.dbsnp.path", "grch38.dbsnp.index_path",
        "grch38.af.path", "grch38.af.index_path",
        "chains.grch37_to_grch38.path",
        "chains.grch38_to_grch37.path",
    ],
}

OPTIONAL_CANONICAL = [
    "grch37.af.path", "grch37.af.index_path",
    "grch38.fasta.path", "grch38.fasta.index_path",
    "grch38.dbsnp.path", "grch38.dbsnp.index_path",
    "grch38.af.path", "grch38.af.index_path",
    "chains.grch38_to_grch37.path",
]

REQUIRED_PACKAGES = ["gwaslab", "pandas", "yaml", "pysam", "pyfaidx"]


def load_bundle(path: str | Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError("reference bundle must contain a YAML mapping")
    return data


def dotted_get(data: dict[str, Any], key: str) -> Any:
    cur: Any = data
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _path_state(value: Any) -> dict[str, Any]:
    if not value or not isinstance(value, str):
        return {"value": value, "exists": False, "matches": []}
    expanded = os.path.expanduser(os.path.expandvars(value))
    if any(ch in expanded for ch in "*?["):
        matches = sorted(glob.glob(expanded))
        return {"value": expanded, "exists": bool(matches), "matches": matches}
    p = Path(expanded)
    return {"value": str(p), "exists": p.exists(), "matches": [str(p)] if p.exists() else []}


def check_readiness(bundle_path: str | Path, output_dir: str | Path,
                    profile: str = "canonical-grch37-derived-grch38") -> dict[str, Any]:
    if profile not in PROFILE_REQUIREMENTS:
        raise ValueError(f"unknown readiness profile: {profile}")
    bundle = load_bundle(bundle_path)
    required = []
    missing = []
    for key in PROFILE_REQUIREMENTS[profile]:
        state = _path_state(dotted_get(bundle, key))
        rec = {"key": key, **state}
        required.append(rec)
        if not state["exists"]:
            missing.append(rec)

    optional_keys = OPTIONAL_CANONICAL if profile == "canonical-grch37-derived-grch38" else []
    optional = [{"key": k, **_path_state(dotted_get(bundle, k))} for k in optional_keys]

    package_checks = []
    for package in REQUIRED_PACKAGES:
        try:
            module = importlib.import_module(package)
            version = getattr(module, "__version__", None)
            package_checks.append({"package": package, "ok": True, "version": version})
        except Exception as exc:  # environment audit, not scientific logic
            package_checks.append({"package": package, "ok": False, "error": str(exc)})

    out = Path(output_dir).expanduser()
    output_ok = True
    output_error = None
    try:
        out.mkdir(parents=True, exist_ok=True)
        probe = out / ".gwas_harmonizer_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except Exception as exc:
        output_ok = False
        output_error = str(exc)

    packages_ok = all(x["ok"] for x in package_checks)
    return {
        "profile": profile,
        "ready": not missing and packages_ok and output_ok,
        "reference_bundle": str(Path(bundle_path).expanduser()),
        "required_assets": required,
        "optional_assets": optional,
        "missing_assets": missing,
        "package_checks": package_checks,
        "output_directory": str(out),
        "output_directory_writable": output_ok,
        "output_directory_error": output_error,
    }


def dump_report(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, sort_keys=True)
