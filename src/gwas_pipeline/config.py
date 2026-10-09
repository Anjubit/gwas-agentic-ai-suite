from __future__ import annotations

import json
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

            if value in {">", "|"}:
                folded = []
                idx += 1
                while idx < len(lines):
                    nested_raw = lines[idx]
                    nested_stripped = nested_raw.strip()
                    nested_indent = len(nested_raw) - len(nested_raw.lstrip(" "))
                    if nested_stripped and not nested_stripped.startswith("#") and nested_indent <= current_indent:
                        break
                    if nested_stripped and not nested_stripped.startswith("#"):
                        folded.append(nested_stripped)
                    idx += 1
                mapping[key] = " ".join(folded) if value == ">" else "\n".join(folded)
                continue

            if value == "":
                nested, idx = parse_block(idx + 1, indent + 2)
                mapping[key] = nested
                continue

            mapping[key] = _parse_scalar(value)
            idx += 1

        return mapping, idx

    data, _ = parse_block(0, 0)
    return data or {}


def _load_yaml(path: Path) -> dict:
    try:
        import yaml
    except ImportError as exc:
        return _load_yaml_fallback(path)

    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return data or {}


def load_config(path: str | Path) -> dict:
    cfg_path = Path(path)
    suffix = cfg_path.suffix.lower()

    if suffix == ".json":
        with cfg_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data or {}

    if suffix in {".yaml", ".yml"}:
        return _load_yaml(cfg_path)

    raise ValueError(f"Unsupported config format for '{cfg_path}'. Use JSON or YAML.")


def require_keys(data: dict, required: list[str], label: str) -> None:
    missing = [key for key in required if key not in data or data[key] in (None, "")]
    if missing:
        joined = ", ".join(missing)
        raise ValueError(f"{label} is missing required keys: {joined}")
