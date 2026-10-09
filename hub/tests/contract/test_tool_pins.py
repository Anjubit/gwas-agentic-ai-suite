"""Tool repositories are pinned to a tag and full commit each (configs/tool_pins.yaml)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from gwas_agentic_ai.provenance.pins import load_tool_pins, pin_status

ROOT = Path(__file__).resolve().parents[2]
TOOLS = {"gwas-build-agent", "gwas-harmonization-main", "gwas-postgwas", "literature-evidence-agent-ollama"}


def test_every_tool_is_pinned_to_a_tag_and_full_commit():
    pins = load_tool_pins()
    assert set(pins) == TOOLS
    for pin in pins.values():
        assert re.fullmatch(r"v\d+\.\d+(\.\d+)?-[a-z0-9-]+", pin["tag"])
        assert re.fullmatch(r"[0-9a-f]{40}", pin["commit"])


@pytest.mark.parametrize("tool", sorted(TOOLS))
def test_local_tag_resolves_to_the_pinned_commit(tool):
    pin = load_tool_pins()[tool]
    repository = (ROOT / pin["repository"]).resolve()
    if not (repository / ".git").exists():
        pytest.skip(f"{tool} checkout not present at {repository}")
    observed = subprocess.run(
        ["git", "rev-parse", f"{pin['tag']}^{{commit}}"], cwd=repository, capture_output=True, text=True
    ).stdout.strip()
    assert observed == pin["commit"]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def test_pin_status_reports_match_and_drift(tmp_path):
    repo = tmp_path / "tool"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "f").write_text("1")
    _git(repo, "add", "f")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "one")
    pinned = _git(repo, "rev-parse", "HEAD")
    pins = {"tool": {"repository": str(repo), "tag": "v0", "commit": pinned}}
    status = pin_status("tool", repo, pins=pins)
    assert status == {"tool": "tool", "tag": "v0", "pinned_commit": pinned, "observed_commit": pinned,
                      "matches_pin": True, "dirty": False}
    (repo / "f").write_text("2")
    assert pin_status("tool", repo, pins=pins)["dirty"] is True
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "two")
    assert pin_status("tool", repo, pins=pins)["matches_pin"] is False
