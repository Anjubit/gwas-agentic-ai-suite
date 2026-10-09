"""Pinned tool-repository versions (configs/tool_pins.yaml) and runtime pin checks."""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

from gwas_agentic_ai.tools.timeouts import GIT_TIMEOUT_SECONDS

_PINS_PATH = Path(__file__).resolve().parents[3] / "configs" / "tool_pins.yaml"


def load_tool_pins(path: str | Path | None = None) -> dict[str, dict[str, str]]:
    data = yaml.safe_load(Path(path or _PINS_PATH).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != "tool_pins.v1":
        raise ValueError("tool pins must be a tool_pins.v1 document")
    return {name: {key: str(value) for key, value in pin.items()} for name, pin in data["tools"].items()}


def _git(repository: Path, *args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=repository, capture_output=True, text=True, check=True,
            timeout=GIT_TIMEOUT_SECONDS,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def pin_status(tool: str, repository: str | Path | None, *, pins: dict | None = None) -> dict[str, object]:
    """Compare a tool checkout's HEAD with its pin; never raises, so it can be recorded as provenance."""
    try:
        pin = (pins if pins is not None else load_tool_pins()).get(tool, {})
    except (OSError, ValueError, yaml.YAMLError):
        pin = {}
    observed = _git(Path(repository), "rev-parse", "HEAD") if repository else None
    status = _git(Path(repository), "status", "--porcelain") if repository else None
    return {
        "tool": tool,
        "tag": pin.get("tag"),
        "pinned_commit": pin.get("commit"),
        "observed_commit": observed,
        "matches_pin": bool(observed) and observed == pin.get("commit"),
        "dirty": bool(status),
    }
