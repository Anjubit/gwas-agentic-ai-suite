# ----------------------------------------------------------------------------
# What:    Fail-fast environment and reference-bundle readiness checks.
# Inputs:  --reference-bundle, --output-dir
# Outputs: PASS/FAIL lines on stdout; non-zero exit on failure
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
from __future__ import annotations

import argparse
import glob
import json
import shutil
import sys
from pathlib import Path


def _parse_scalar(value: str):
    if value in {"null", "Null", "NULL", "~"}:
        return None
    if value in {"true", "True", "TRUE"}:
        return True
    if value in {"false", "False", "FALSE"}:
        return False
    if value.startswith(("'", '"')) and value.endswith(("'", '"')) and len(value) >= 2:
        return value[1:-1]
    try:
        if value.startswith("0") and value != "0" and not value.startswith("0."):
            raise ValueError
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def _load_yaml_fallback(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()

    def next_meaningful(start: int) -> int | None:
        for idx in range(start, len(lines)):
            stripped = lines[idx].strip()
            if stripped and not stripped.startswith("#"):
                return idx
        return None

    def parse_block(start: int, indent: int):
        idx = next_meaningful(start)
        if idx is None:
            return {}, len(lines)

        stripped = lines[idx].lstrip()
        if stripped.startswith("- "):
            items = []
            while idx < len(lines):
                raw = lines[idx]
                current = raw.strip()
                if not current or current.startswith("#"):
                    idx += 1
                    continue
                current_indent = len(raw) - len(raw.lstrip(" "))
                if current_indent < indent:
                    break
                if current_indent != indent or not raw.lstrip().startswith("- "):
                    break
                value = raw.lstrip()[2:].strip()
                if value == "":
                    nested, idx = parse_block(idx + 1, indent + 2)
                    items.append(nested)
                    continue
                items.append(_parse_scalar(value))
                idx += 1
            return items, idx

        mapping = {}
        while idx < len(lines):
            raw = lines[idx]
            current = raw.strip()
            if not current or current.startswith("#"):
                idx += 1
                continue
            current_indent = len(raw) - len(raw.lstrip(" "))
            if current_indent < indent:
                break
            if current_indent != indent:
                break
            if ":" not in current:
                raise ValueError(f"Unsupported YAML syntax in '{path}' at line {idx + 1}: {current}")
            key, value = current.split(":", 1)
            key = key.strip()
            value = value.strip()

            if value == "":
                nested, idx = parse_block(idx + 1, indent + 2)
                mapping[key] = nested
                continue

            mapping[key] = _parse_scalar(value)
            idx += 1

        return mapping, idx

    data, _ = parse_block(0, 0)
    return data or {}


def load_config(path: str | Path) -> dict:
    cfg_path = Path(path)
    suffix = cfg_path.suffix.lower()
    if suffix == ".json":
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    if suffix in {".yaml", ".yml"}:
        try:
            import yaml
        except ImportError:
            return _load_yaml_fallback(cfg_path)
        return yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    raise ValueError(f"Unsupported config format for '{cfg_path}'. Use JSON or YAML.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fail-fast readiness checks for the GWAS Harmonization skill.")
    parser.add_argument("--reference-bundle", required=True, help="Path to reference-bundle metadata YAML or JSON.")
    parser.add_argument("--output-dir", required=True, help="Planned output directory for the next run.")
    parser.add_argument(
        "--require-cli",
        action="append",
        default=[],
        help="Optional CLI tool that becomes required for the selected run profile. Repeat as needed.",
    )
    return parser


def check_python() -> tuple[bool, str]:
    version = sys.version_info
    ok = version >= (3, 11)
    return ok, f"{version.major}.{version.minor}.{version.micro}"


def check_import(module_name: str) -> tuple[bool, str]:
    try:
        __import__(module_name)
    except Exception as exc:
        return False, str(exc)
    return True, "ok"


def check_cli(name: str) -> tuple[bool, str]:
    resolved = shutil.which(name)
    if not resolved:
        return False, "missing from PATH"
    return True, resolved


def _asset_checks(bundle: dict) -> list[tuple[str, str]]:
    return [
        ("grch37.fasta.path", bundle["grch37"]["fasta"]["path"]),
        ("grch37.fasta.index_path", bundle["grch37"]["fasta"]["index_path"]),
        ("grch37.dbsnp.path", bundle["grch37"]["dbsnp"]["path"]),
        ("grch37.dbsnp.index_path", bundle["grch37"]["dbsnp"]["index_path"]),
        ("grch37.af.path", bundle["grch37"]["af"]["path"]),
        ("grch37.af.index_path", bundle["grch37"]["af"]["index_path"]),
        ("grch38.fasta.path", bundle["grch38"]["fasta"]["path"]),
        ("grch38.fasta.index_path", bundle["grch38"]["fasta"]["index_path"]),
        ("grch38.dbsnp.path", bundle["grch38"]["dbsnp"]["path"]),
        ("grch38.dbsnp.index_path", bundle["grch38"]["dbsnp"]["index_path"]),
        ("grch38.af.path", bundle["grch38"]["af"]["path"]),
        ("grch38.af.index_path", bundle["grch38"]["af"]["index_path"]),
        ("chains.grch37_to_grch38.path", bundle["chains"]["grch37_to_grch38"]["path"]),
        ("chains.grch38_to_grch37.path", bundle["chains"]["grch38_to_grch37"]["path"]),
    ]


def _path_exists(raw_path: str) -> tuple[bool, str]:
    if any(char in raw_path for char in "*?[]"):
        matches = sorted(glob.glob(raw_path))
        if not matches:
            return False, f"no matches for glob -> {raw_path}"
        return True, f"{len(matches)} matches"
    path = Path(raw_path)
    if path.exists():
        return True, str(path)
    return False, f"not found -> {path}"


def check_bundle(bundle_path: Path) -> tuple[bool, list[str]]:
    messages: list[str] = []
    try:
        bundle = load_config(bundle_path)
    except Exception as exc:
        return False, [f"bundle parse failed: {exc}"]

    required_top = ["bundle_name", "bundle_version", "bundle_root", "grch37", "grch38", "chains"]
    missing_top = [key for key in required_top if key not in bundle]
    if missing_top:
        return False, [f"bundle missing top-level keys: {', '.join(missing_top)}"]

    ok = True
    for label, raw_path in _asset_checks(bundle):
        if not raw_path:
            ok = False
            messages.append(f"{label}: missing path value")
            continue
        exists, detail = _path_exists(raw_path)
        if exists:
            messages.append(f"{label}: ok ({detail})")
        else:
            ok = False
            messages.append(f"{label}: {detail}")
    return ok, messages


def check_output_dir(path: Path) -> tuple[bool, str]:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".readiness_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except Exception as exc:
        return False, str(exc)
    return True, "ok"


def main() -> int:
    args = build_parser().parse_args()

    failures = 0
    required_modules = ["gwaslab", "pandas", "yaml", "pysam", "pyfaidx"]
    required_clis = ["CrossMap"]
    optional_clis = list(dict.fromkeys(args.require_cli))

    py_ok, py_detail = check_python()
    print(f"[python] {'PASS' if py_ok else 'FAIL'} {py_detail}")
    if not py_ok:
        failures += 1

    for module_name in required_modules:
        ok, detail = check_import(module_name)
        print(f"[python-package] {'PASS' if ok else 'FAIL'} {module_name}: {detail}")
        if not ok:
            failures += 1

    for cli_name in required_clis:
        ok, detail = check_cli(cli_name)
        print(f"[cli-required] {'PASS' if ok else 'FAIL'} {cli_name}: {detail}")
        if not ok:
            failures += 1

    for cli_name in optional_clis:
        ok, detail = check_cli(cli_name)
        print(f"[cli-profile] {'PASS' if ok else 'FAIL'} {cli_name}: {detail}")
        if not ok:
            failures += 1

    bundle_ok, bundle_messages = check_bundle(Path(args.reference_bundle))
    print(f"[reference-bundle] {'PASS' if bundle_ok else 'FAIL'} {args.reference_bundle}")
    for message in bundle_messages:
        print(f"  - {message}")
    if not bundle_ok:
        failures += 1

    out_ok, out_detail = check_output_dir(Path(args.output_dir))
    print(f"[output-dir] {'PASS' if out_ok else 'FAIL'} {args.output_dir}: {out_detail}")
    if not out_ok:
        failures += 1

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
